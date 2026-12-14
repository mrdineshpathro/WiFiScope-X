"""V3 configuration. Sensitive values are read from the process environment only."""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_database_url() -> str:
    root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    database = root / "wifiscope-x" / "wifiscope-v2.sqlite3"
    return f"sqlite:///{database}"


def _is_loopback_endpoint(url: str) -> bool:
    parts = urlsplit(url)
    if (parts.scheme != "http" or not parts.hostname or parts.username or parts.password
            or parts.path not in {"", "/"} or parts.query or parts.fragment):
        return False
    try:
        address = ipaddress.ip_address(parts.hostname)
        return address.is_loopback
    except ValueError:
        return parts.hostname.lower() == "localhost"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WIFISCOPE_", env_file=".env", extra="ignore")

    bind_host: str = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    database_url: str = Field(default_factory=_default_database_url)
    sample_interval_seconds: int = Field(default=5, ge=1, le=60)
    inventory_interval_seconds: int = Field(default=60, ge=15, le=3600)
    retention_days: int = Field(default=90, ge=1, le=3650)
    session_lifetime_hours: int = Field(default=12, ge=1, le=720)
    session_cookie_name: str = "wifiscope_session"
    remote_access_enabled: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: [
        "http://localhost:5173", "http://127.0.0.1:5173",
    ])
    allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1", "::1"])
    ollama_enabled: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    redis_url: str | None = None
    timezone: str = "Asia/Kolkata"

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone must be a valid IANA timezone, for example Asia/Kolkata") from exc
        return value

    @field_validator("ollama_base_url")
    @classmethod
    def ollama_must_be_local(cls, value: str) -> str:
        if not _is_loopback_endpoint(value):
            raise ValueError("Ollama must use a local HTTP endpoint (localhost or a loopback IP)")
        return value.rstrip("/")

    @field_validator("session_cookie_name")
    @classmethod
    def valid_cookie_name(cls, value: str) -> str:
        if not value or any(ord(char) < 33 or char in ";,=\\\"" for char in value):
            raise ValueError("invalid session cookie name")
        return value

    @field_validator("cors_origins")
    @classmethod
    def valid_cors_origins(cls, values: list[str]) -> list[str]:
        clean: list[str] = []
        for origin in values:
            parts = urlsplit(origin)
            if parts.scheme not in {"http", "https"} or not parts.netloc or parts.path or parts.query or parts.fragment:
                raise ValueError("CORS origins must be absolute origins without a path")
            if origin not in clean:
                clean.append(origin)
        return clean

    @field_validator("allowed_hosts")
    @classmethod
    def valid_allowed_hosts(cls, values: list[str]) -> list[str]:
        clean = []
        for host in values:
            value = host.strip().lower()
            if not value or any(char in value for char in "/\\?#@"):
                raise ValueError("allowed_hosts must contain hostnames or '*' only")
            if value == "*" and len(values) > 1:
                raise ValueError("wildcard allowed_hosts cannot be combined with other hosts")
            if value not in clean:
                clean.append(value)
        return clean

    def public_configuration(self) -> dict[str, Any]:
        return {
            "version": "3.0.0",
            "bind_host": self.bind_host,
            "port": self.port,
            "allowed_hosts": self.allowed_hosts,
            "remote_access_enabled": self.remote_access_enabled,
            "database_dialect": self.database_url.split(":", 1)[0].split("+", 1)[0],
            "timezone": self.timezone,
            "ollama_enabled": self.ollama_enabled,
            "ollama_model": self.ollama_model if self.ollama_enabled else None,
            "redis_enabled": bool(self.redis_url),
            "dns_scope": "aggregate-only",
            "device_bandwidth": "unavailable without an authenticated per-device exporter",
            "topology": "unavailable without an authorized router topology source",
        }
