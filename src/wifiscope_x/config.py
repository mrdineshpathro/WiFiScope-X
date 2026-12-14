"""Configuration defaults and privacy-safe environment parsing."""
from __future__ import annotations

import os


def dashboard_token() -> str | None:
    return os.environ.get("WIFISCOPE_DASHBOARD_TOKEN") or None


def default_interval() -> float:
    raw = os.environ.get("WIFISCOPE_INTERVAL", "5")
    try:
        return max(1.0, min(60.0, float(raw)))
    except ValueError:
        return 5.0
