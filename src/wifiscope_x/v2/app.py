"""FastAPI V3 application factory with backward-compatible V2 routes."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .auth import _resolve_user, get_current_user, router as auth_router
from .config import Settings
from .database import Database
from .events import EventBroker
from .routers import RouterRegistry
from .services import (build_snapshot, collect_passive_devices, collect_passive_interfaces,
                       iso_utc, purge_retained_data, read_runtime_settings,
                       sample_host_counters, store_interfaces, upsert_observations)

logger = logging.getLogger("wifiscope.v3")
WEB_DIR = Path(__file__).with_name("web")


def _read_snapshot(database: Database, interval: int, timezone_default: str = "Asia/Kolkata") -> dict:
    db = database.session()
    try:
        return build_snapshot(db, sample_interval=interval, timezone_default=timezone_default)
    finally:
        db.close()


def _run_sampling_cycle(app: FastAPI) -> dict:
    database: Database = app.state.database
    db = database.session()
    result: dict = {"sample_count": 0, "inventory_refreshed": False}
    try:
        samples = sample_host_counters(db)
        result["sample_count"] = len(samples)
        interval = int(app.state.runtime["inventory_interval_seconds"])
        now = time.monotonic()
        if now - app.state.last_inventory_refresh >= interval:
            observations = collect_passive_devices()
            counts = upsert_observations(db, observations)
            interfaces = collect_passive_interfaces()
            store_interfaces(db, interfaces)
            result["inventory_refreshed"] = True
            result["inventory"] = counts
            app.state.last_inventory_refresh = now
        if now - app.state.last_retention_purge >= 86400:
            result["retention"] = purge_retained_data(db, int(app.state.runtime["retention_days"]))
            app.state.last_retention_purge = now
        app.state.sampler_last_ok = time.time()
        app.state.sampler_last_error = None
        return result
    finally:
        db.close()


async def _sampler(app: FastAPI) -> None:
    while True:
        try:
            result = await asyncio.to_thread(_run_sampling_cycle, app)
            await app.state.event_broker.publish({"kind": "snapshot_invalidated"})
            redis = getattr(app.state, "redis", None)
            if redis is not None:
                try:
                    # Redis carries only an invalidation signal, never device/DNS records.
                    await redis.publish("wifiscope:v3:snapshot-invalidated", "1")
                except Exception as exc:  # noqa: BLE001 - optional notification bus must not stop sampling
                    app.state.redis_status = f"disconnected ({type(exc).__name__})"
            app.state.sampler_last_result = result
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - keep a safe diagnostic without logging collected data
            app.state.sampler_last_error = type(exc).__name__
            logger.warning("Background sampler cycle failed (%s)", type(exc).__name__)
        delay = max(1, min(60, int(app.state.runtime.get("sample_interval_seconds", 5))))
        await asyncio.sleep(delay)


async def _redis_listener(app: FastAPI) -> None:
    redis = app.state.redis
    pubsub = redis.pubsub()
    try:
        await pubsub.subscribe("wifiscope:v3:snapshot-invalidated")
        async for message in pubsub.listen():
            if message.get("type") == "message":
                await app.state.event_broker.publish({"kind": "snapshot_invalidated"})
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - Redis is optional
        app.state.redis_status = f"disconnected ({type(exc).__name__})"
        logger.warning("Optional Redis event listener stopped (%s)", type(exc).__name__)
    finally:
        try:
            await pubsub.aclose()
        except Exception:
            pass


async def _initialize_redis(app: FastAPI) -> None:
    settings = app.state.settings
    app.state.redis = None
    app.state.redis_status = "disabled"
    if not settings.redis_url:
        return
    try:
        from redis.asyncio import Redis
        redis = Redis.from_url(settings.redis_url, decode_responses=True,
                               socket_connect_timeout=2, socket_timeout=2)
        await redis.ping()
        app.state.redis = redis
        app.state.redis_status = "connected"
    except ImportError:
        app.state.redis_status = "configured but the optional redis package is not installed"
    except Exception as exc:  # noqa: BLE001 - core falls back to in-process events
        app.state.redis_status = f"unavailable ({type(exc).__name__})"
        logger.warning("Optional Redis is unavailable; using the in-process event queue")


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    settings = settings or Settings()
    database = database or Database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database.upgrade()
        with database.session() as db:
            app.state.runtime.update(read_runtime_settings(db, {
                "sample_interval_seconds": settings.sample_interval_seconds,
                "inventory_interval_seconds": settings.inventory_interval_seconds,
                "retention_days": settings.retention_days,
            }))
        await _initialize_redis(app)
        sampler_task = asyncio.create_task(_sampler(app), name="wifiscope-v3-sampler")
        redis_task = None
        if app.state.redis is not None:
            redis_task = asyncio.create_task(_redis_listener(app), name="wifiscope-v3-redis-events")
        try:
            yield
        finally:
            sampler_task.cancel()
            if redis_task is not None:
                redis_task.cancel()
            await asyncio.gather(*(task for task in (sampler_task, redis_task) if task is not None),
                                 return_exceptions=True)
            if app.state.redis is not None:
                try:
                    await app.state.redis.aclose()
                except Exception:
                    pass
            database.dispose()

    app = FastAPI(title="WiFiScope X API", version=__version__, docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.database = database
    app.state.web_dir = WEB_DIR
    app.state.event_broker = EventBroker()
    app.state.router_registry = RouterRegistry()
    app.state.runtime = {
        "sample_interval_seconds": settings.sample_interval_seconds,
        "inventory_interval_seconds": settings.inventory_interval_seconds,
        "retention_days": settings.retention_days,
    }
    app.state.last_inventory_refresh = 0.0
    app.state.last_retention_purge = 0.0
    app.state.sampler_last_ok = None
    app.state.sampler_last_error = None
    app.state.sampler_last_result = None

    allowed_hosts = list(dict.fromkeys([*settings.allowed_hosts, "localhost", "127.0.0.1", "::1", "testserver"]))
    if "*" in allowed_hosts and not settings.remote_access_enabled:
        allowed_hosts.remove("*")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type", "X-Requested-With"])

    @app.middleware("http")
    async def security_headers_and_csrf(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/") and origin:
            own_origin = f"{request.url.scheme}://{request.url.netloc}"
            if origin.rstrip("/") != own_origin and origin not in settings.cors_origins:
                return JSONResponse(status_code=403, content={"detail": "Request origin is not trusted"})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self' ws: wss:; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # Preserve the V2 namespace while publishing the stable V3 API paths.
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(auth_router, prefix="/api/v3/auth")
    from .api import router as api_router
    app.include_router(api_router, prefix="/api")
    app.include_router(api_router, prefix="/api/v3")

    @app.get("/api/v3/health", include_in_schema=False)
    @app.get("/api/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok", "product": "WiFiScope X", "version": __version__}

    @app.get("/api/v3/openapi.json", include_in_schema=False)
    @app.get("/api/openapi.json", include_in_schema=False)
    def openapi(_user=Depends(get_current_user)):
        return app.openapi()

    @app.get("/api/v3/events", include_in_schema=False)
    @app.get("/api/events", include_in_schema=False)
    async def events(request: Request, _user=Depends(get_current_user)):
        async def stream():
            queue = await app.state.event_broker.subscribe()
            try:
                initial = await asyncio.to_thread(
                    _read_snapshot, database, int(app.state.runtime["sample_interval_seconds"]),
                    app.state.settings.timezone,
                )
                yield f"event: snapshot\ndata: {json.dumps(initial, ensure_ascii=False, separators=(',', ':'))}\n\n"
                while not await request.is_disconnected():
                    try:
                        await asyncio.wait_for(queue.get(), timeout=max(15, int(app.state.runtime["sample_interval_seconds"]) * 3))
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    snapshot = await asyncio.to_thread(
                        _read_snapshot, database, int(app.state.runtime["sample_interval_seconds"]),
                        app.state.settings.timezone,
                    )
                    yield f"event: snapshot\ndata: {json.dumps(snapshot, ensure_ascii=False, separators=(',', ':'))}\n\n"
            finally:
                await app.state.event_broker.unsubscribe(queue)
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})

    @app.websocket("/api/v3/ws")
    @app.websocket("/api/ws")
    async def websocket_events(websocket: WebSocket):
        db = database.session()
        try:
            user = _resolve_user(websocket, db)
        finally:
            db.close()
        if user is None:
            await websocket.close(code=4401, reason="Authentication required")
            return
        await websocket.accept()
        queue = await app.state.event_broker.subscribe()
        try:
            while True:
                snapshot = await asyncio.to_thread(
                    _read_snapshot, database, int(app.state.runtime["sample_interval_seconds"]),
                    app.state.settings.timezone,
                )
                await websocket.send_json({"type": "snapshot", "data": snapshot})
                try:
                    await asyncio.wait_for(queue.get(), timeout=max(15, int(app.state.runtime["sample_interval_seconds"]) * 3))
                except asyncio.TimeoutError:
                    await websocket.send_json({"type": "heartbeat", "at": iso_utc(datetime.now(timezone.utc))})
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await app.state.event_broker.unsubscribe(queue)

    if WEB_DIR.is_dir() and (WEB_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets")), name="v3-assets")

    @app.get("/", include_in_schema=False)
    def frontend_root():
        index = WEB_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse("<h1>WiFiScope X 3.0.0</h1><p>Build the React client in frontend/ to enable the browser dashboard.</p>", status_code=503)

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def frontend_routes(frontend_path: str):
        if frontend_path.startswith(("api/", "assets/")) or frontend_path in {"api", "assets"}:
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        target = (WEB_DIR / frontend_path).resolve()
        try:
            target.relative_to(WEB_DIR.resolve())
        except ValueError:
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if target.is_file():
            return FileResponse(target)
        index = WEB_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(status_code=404, content={"detail": "Frontend has not been built"})

    return app


app = create_app()
