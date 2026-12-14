"""SQLAlchemy models for the V2 authenticated application data store."""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "wifiscope_v2_users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'viewer')", name="ck_v2_user_role"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = "wifiscope_v2_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    user: Mapped[User] = relationship(back_populates="sessions")


class Device(Base):
    __tablename__ = "wifiscope_v2_devices"
    __table_args__ = (
        CheckConstraint("source NOT LIKE 'simulated%' AND source NOT LIKE 'synthetic%'", name="ck_v2_device_not_synthetic"),
        Index("ix_v2_device_last_seen", "last_seen"),
    )

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    mac: Mapped[str | None] = mapped_column(String(17), nullable=True, index=True)
    hostname: Mapped[str | None] = mapped_column(String(253), nullable=True, index=True)
    alias: Mapped[str | None] = mapped_column(String(128), nullable=True)
    addresses_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    interface: Mapped[str | None] = mapped_column(String(64), nullable=True)
    connection_type: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    neighbor_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    manufacturer_estimated: Mapped[str | None] = mapped_column(String(128), nullable=True)
    category_estimated: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    os_estimated: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    flagged_unknown: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class InterfaceState(Base):
    __tablename__ = "wifiscope_v2_interfaces"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    mac: Mapped[str | None] = mapped_column(String(17), nullable=True)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class BandwidthSample(Base):
    __tablename__ = "wifiscope_v2_bandwidth_samples"
    __table_args__ = (
        CheckConstraint("source = 'local_host_interface'", name="ck_v2_sample_source"),
        CheckConstraint("scope = 'host_interface'", name="ck_v2_sample_scope"),
        Index("ix_v2_sample_interface_time", "interface", "captured_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    captured_at: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    interface: Mapped[str] = mapped_column(String(64), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="host_interface")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="local_host_interface")
    rx_total_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    tx_total_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    rx_delta_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    tx_delta_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    rx_bytes_per_second: Mapped[float] = mapped_column(Float, nullable=False)
    tx_bytes_per_second: Mapped[float] = mapped_column(Float, nullable=False)


class DomainAggregate(Base):
    __tablename__ = "wifiscope_v2_domain_aggregates"
    __table_args__ = (UniqueConstraint("domain", "hour_start", "source", name="uq_v2_domain_hour_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain: Mapped[str] = mapped_column(String(253), nullable=False, index=True)
    hour_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    record_types_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)


class AlertRule(Base):
    __tablename__ = "wifiscope_v2_alert_rules"
    __table_args__ = (
        CheckConstraint("kind IN ('new_device', 'rx_rate_bps', 'tx_rate_bps')", name="ck_v2_alert_rule_kind"),
        CheckConstraint("threshold_bps IS NULL OR threshold_bps > 0", name="ck_v2_alert_threshold"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold_bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    interface_filter: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class NetworkAlert(Base):
    __tablename__ = "wifiscope_v2_alerts"
    __table_args__ = (Index("ix_v2_alert_occurred", "occurred_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("wifiscope_v2_alert_rules.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="SET NULL"), nullable=True)


class AuditEvent(Base):
    __tablename__ = "wifiscope_v2_audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class AppSetting(Base):
    __tablename__ = "wifiscope_v2_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="SET NULL"), nullable=True)


class ReportRecord(Base):
    __tablename__ = "wifiscope_v2_report_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    format: Mapped[str] = mapped_column(String(12), nullable=False)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    byte_length: Mapped[int] = mapped_column(Integer, nullable=False)
    records_included: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("wifiscope_v2_users.id", ondelete="SET NULL"), nullable=True)
