"""Validated API request models; mutations reject unknown fields."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _password(value: str) -> str:
    if len(value) < 14 or len(value) > 128:
        raise ValueError("password must contain 14–128 characters")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("password cannot contain control characters")
    return value


class SetupRequest(StrictModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    display_name: str = Field(min_length=1, max_length=128)
    password: str

    _validate_password = field_validator("password")(_password)


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class CreateUserRequest(StrictModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    display_name: str = Field(min_length=1, max_length=128)
    password: str
    role: Literal["admin", "viewer"] = "viewer"

    _validate_password = field_validator("password")(_password)


class UpdateUserRequest(StrictModel):
    role: Literal["admin", "viewer"] | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_change(self) -> "UpdateUserRequest":
        if not self.model_fields_set:
            raise ValueError("provide a role or active status to update")
        return self


class ChangePasswordRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str

    _validate_password = field_validator("new_password")(_password)


class AliasUpdate(StrictModel):
    alias: str | None = Field(default=None, max_length=128)

    @field_validator("alias")
    @classmethod
    def printable_alias(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            raise ValueError("alias must contain 1–128 printable characters, or be null to clear it")
        return value.strip() if value else value


class AlertRuleCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["new_device", "rx_rate_bps", "tx_rate_bps"]
    threshold_bps: float | None = Field(default=None, gt=0, le=1_000_000_000_000)
    interface_filter: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_threshold(self) -> "AlertRuleCreate":
        if self.kind == "new_device" and self.threshold_bps is not None:
            raise ValueError("new-device rules do not have a rate threshold")
        if self.kind != "new_device" and self.threshold_bps is None:
            raise ValueError("rate rules require a bytes-per-second threshold")
        return self


class AlertRuleUpdate(StrictModel):
    enabled: bool


class MonitoringSettingsUpdate(StrictModel):
    sample_interval_seconds: int | None = Field(default=None, ge=1, le=60)
    inventory_interval_seconds: int | None = Field(default=None, ge=15, le=3600)
    retention_days: int | None = Field(default=None, ge=1, le=3650)

    @model_validator(mode="after")
    def require_change(self) -> "MonitoringSettingsUpdate":
        if not self.model_fields_set:
            raise ValueError("provide at least one supported setting")
        return self


class DashboardPreferencesUpdate(StrictModel):
    widgets: list[Literal["interfaces", "neighbors", "gateway", "alerts"]] = Field(
        min_length=1, max_length=4,
    )

    @field_validator("widgets")
    @classmethod
    def widgets_must_be_unique(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("dashboard widgets must be unique")
        return value


class TimezoneUpdate(StrictModel):
    timezone: str = Field(min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def valid_iana_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone must be a valid IANA timezone, for example Asia/Kolkata") from exc
        return value


class ReportRequest(StrictModel):
    format: Literal["json", "csv", "html"] = "json"


class AssistantRequest(StrictModel):
    question: str = Field(min_length=5, max_length=500)


class AlertAcknowledge(StrictModel):
    acknowledged: bool = True
