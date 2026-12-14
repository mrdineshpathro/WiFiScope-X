"""First-run bootstrap, password authentication, opaque sessions and administrator controls."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta, timezone
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import AppSetting, User, UserSession, utc_now
from .schemas import (ChangePasswordRequest, CreateUserRequest, LoginRequest, SetupRequest,
                      UpdateUserRequest)
from .services import audit, user_dict

router = APIRouter(prefix="/api/auth", tags=["authentication"])
_LOGIN_WINDOW_SECONDS = 60
_LOGIN_MAX_ATTEMPTS = 8
_login_attempts: dict[str, deque[float]] = defaultdict(deque)
_login_lock = threading.Lock()


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.database.session()
    try:
        yield session
    finally:
        session.close()


def _hash_password(password: str, *, salt: bytes | None = None, n: int = 2**14) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=8, p=1, dklen=64)
    return "scrypt${}${}${}${}${}".format(n, 8, 1, base64.urlsafe_b64encode(salt).decode(),
                                             base64.urlsafe_b64encode(digest).decode())


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, raw_n, raw_r, raw_p, salt_text, hash_text = encoded.split("$", 5)
        n, r, p = int(raw_n), int(raw_r), int(raw_p)
        if algorithm != "scrypt" or n < 2**12 or n > 2**18 or r != 8 or p != 1:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(hash_text.encode())
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, MemoryError):
        return False


def _client_is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
        return address.is_loopback or bool(getattr(address, "ipv4_mapped", None) and address.ipv4_mapped.is_loopback)
    except ValueError:
        return False


def _bearer_or_cookie(request: Request) -> str | None:
    authorization = request.headers.get("Authorization", "")
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() == "bearer" and value:
        return value.strip()
    return request.cookies.get(request.app.state.settings.session_cookie_name)


def _resolve_user(request: Request, db: Session) -> User | None:
    token = _bearer_or_cookie(request)
    if not token or len(token) > 256:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    stored = db.get(UserSession, token_hash)
    if stored is None:
        return None
    expiry = stored.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= utc_now():
        db.delete(stored)
        db.commit()
        return None
    user = db.get(User, stored.user_id)
    if user is None or not user.active:
        db.delete(stored)
        db.commit()
        return None
    seen = stored.last_seen_at
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    if (utc_now() - seen).total_seconds() > 300:
        stored.last_seen_at = utc_now()
        db.commit()
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    return _resolve_user(request, db)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _resolve_user(request, db)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator role required")
    return user


def _issue_session(request: Request, response: Response, db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(40)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    expires = utc_now() + timedelta(hours=request.app.state.settings.session_lifetime_hours)
    db.add(UserSession(token_hash=digest, user_id=user.id, expires_at=expires))
    db.commit()
    response.set_cookie(
        key=request.app.state.settings.session_cookie_name,
        value=raw,
        max_age=request.app.state.settings.session_lifetime_hours * 3600,
        expires=expires,
        path="/",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return raw


def _login_rate_limited(request: Request, *, record: bool) -> bool:
    peer = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _login_lock:
        attempts = _login_attempts[peer]
        while attempts and now - attempts[0] > _LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        blocked = len(attempts) >= _LOGIN_MAX_ATTEMPTS
        if record and not blocked:
            attempts.append(now)
        if len(_login_attempts) > 2048:
            expired = [key for key, values in _login_attempts.items()
                       if not values or now - values[-1] > _LOGIN_WINDOW_SECONDS * 2]
            for key in expired:
                _login_attempts.pop(key, None)
        return blocked


@router.get("/status")
def auth_status(request: Request, db: Session = Depends(get_db)) -> dict:
    user_count = int(db.scalar(select(func.count(User.id))) or 0)
    user = _resolve_user(request, db)
    return {"setup_required": user_count == 0, "authenticated": user is not None,
            "user": user_dict(user) if user else None, "session_lifetime_hours": request.app.state.settings.session_lifetime_hours}


@router.post("/setup", status_code=status.HTTP_201_CREATED)
def setup_admin(payload: SetupRequest, request: Request, response: Response,
                db: Session = Depends(get_db)) -> dict:
    if not _client_is_loopback(request):
        raise HTTPException(status_code=403, detail="First-run administrator setup is local-only; use the loopback browser URL")
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(status_code=409, detail="Initial setup has already been completed")
    normalized = payload.username.strip().lower()
    display_name = payload.display_name.strip()
    if not display_name or any(ord(char) < 32 or ord(char) == 127 for char in display_name):
        raise HTTPException(status_code=422, detail="display name must contain printable characters")
    user = User(username=normalized, display_name=display_name, password_hash=_hash_password(payload.password), role="admin")
    try:
        db.add(user)
        db.flush()
        db.add(AppSetting(key="setup_complete", value="true", updated_by=user.id))
        audit(db, user.id, "initial_admin_created", user.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Initial setup has already been completed") from exc
    db.refresh(user)
    _issue_session(request, response, db, user)
    return {"user": user_dict(user), "message": "Administrator account created"}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response,
          db: Session = Depends(get_db)) -> dict:
    if _login_rate_limited(request, record=False):
        raise HTTPException(status_code=429, detail="Too many login attempts; wait before trying again")
    username = payload.username.strip().lower()
    user = db.scalar(select(User).where(User.username == username))
    valid = user is not None and user.active and _verify_password(payload.password, user.password_hash)
    _login_rate_limited(request, record=True)
    if not valid:
        # Keep the response and hash workload similar for unknown usernames.
        if user is None:
            _verify_password(payload.password, _hash_password("not-a-real-user-password"))
        raise HTTPException(status_code=401, detail="Invalid username or password")
    _issue_session(request, response, db, user)
    audit(db, user.id, "login_succeeded", user.id)
    db.commit()
    with _login_lock:
        _login_attempts.pop(request.client.host if request.client else "unknown", None)
    return {"user": user_dict(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    token = _bearer_or_cookie(request)
    if token and len(token) <= 256:
        session = db.get(UserSession, hashlib.sha256(token.encode("utf-8")).hexdigest())
        if session:
            audit(db, session.user_id, "logout", session.user_id)
            db.delete(session)
            db.commit()
    response.delete_cookie(key=request.app.state.settings.session_cookie_name, path="/",
                           httponly=True, secure=request.url.scheme == "https", samesite="strict")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"user": user_dict(user)}


@router.patch("/password")
def change_password(payload: ChangePasswordRequest, request: Request, response: Response,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if not _verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = _hash_password(payload.new_password)
    db.query(UserSession).filter(UserSession.user_id == user.id).delete(synchronize_session=False)
    audit(db, user.id, "password_changed", user.id)
    db.commit()
    _issue_session(request, response, db, user)
    return {"ok": True, "message": "Password updated; other sessions were revoked"}


@router.get("/users")
def list_users(_admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    users = db.scalars(select(User).order_by(User.username.asc())).all()
    return {"items": [user_dict(user) for user in users]}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(payload: CreateUserRequest, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    username = payload.username.strip().lower()
    display_name = payload.display_name.strip()
    if not display_name or any(ord(char) < 32 or ord(char) == 127 for char in display_name):
        raise HTTPException(status_code=422, detail="display name must contain printable characters")
    user = User(username=username, display_name=display_name, password_hash=_hash_password(payload.password), role=payload.role)
    db.add(user)
    try:
        db.flush()
        audit(db, admin.id, "user_created", user.id, {"role": user.role})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username is already in use") from exc
    db.refresh(user)
    return {"user": user_dict(user)}


@router.patch("/users/{user_id}")
def update_user(user_id: str, payload: UpdateUserRequest, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role is None and "role" in payload.model_fields_set:
        raise HTTPException(status_code=422, detail="role cannot be null")
    if payload.active is None and "active" in payload.model_fields_set:
        raise HTTPException(status_code=422, detail="active cannot be null")
    next_role = payload.role if payload.role is not None else user.role
    next_active = payload.active if payload.active is not None else user.active
    if user.active and user.role == "admin" and (not next_active or next_role != "admin"):
        active_admins = int(db.scalar(select(func.count(User.id)).where(User.active.is_(True), User.role == "admin")) or 0)
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="At least one active administrator must remain")
    user.role, user.active = next_role, next_active
    if not user.active or user.role != "admin":
        db.query(UserSession).filter(UserSession.user_id == user.id).delete(synchronize_session=False)
    audit(db, admin.id, "user_updated", user.id, {"role": user.role, "active": user.active})
    db.commit()
    return {"user": user_dict(user)}
