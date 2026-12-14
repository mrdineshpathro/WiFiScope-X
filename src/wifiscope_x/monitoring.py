"""Host interface counters. These are never presented as per-device traffic."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .network import _json_command


def read_interface_counters() -> dict[str, dict[str, int]]:
    """Return kernel RX/TX byte counters, preferring the stable `/proc/net/dev` ABI."""
    counters: dict[str, dict[str, int]] = {}
    try:
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            if ":" not in line:
                continue
            name, values = line.split(":", 1)
            fields = values.split()
            if len(fields) >= 9:
                counters[name.strip()] = {"rx_bytes": int(fields[0]), "tx_bytes": int(fields[8])}
    except (OSError, ValueError):
        pass
    if counters:
        return counters
    # Fallback for platforms where `/proc/net/dev` is unavailable.
    rows = _json_command(["ip", "-s", "-j", "link", "show"])
    if isinstance(rows, list):
        for row in rows:
            stats = row.get("stats64") or row.get("stats") or {}
            rx = stats.get("rx", {})
            tx = stats.get("tx", {})
            if row.get("ifname") and isinstance(rx, dict) and isinstance(tx, dict):
                counters[row["ifname"]] = {"rx_bytes": int(rx.get("bytes", 0)), "tx_bytes": int(tx.get("bytes", 0))}
    return counters


def counter_delta(previous: int, current: int) -> int:
    """Calculate a non-negative delta; after a counter reset, start at the new value."""
    previous, current = max(0, int(previous)), max(0, int(current))
    return current - previous if current >= previous else current


def _human_bytes(value: int | float) -> dict[str, float]:
    amount = max(0.0, float(value))
    return {
        "bytes": amount,
        "kilobytes_decimal": amount / 1_000,
        "megabytes_decimal": amount / 1_000_000,
        "gigabytes_decimal": amount / 1_000_000_000,
        "mebibytes_binary": amount / (1024 ** 2),
        "gibibytes_binary": amount / (1024 ** 3),
    }


def record_sample(db, counters: dict[str, dict[str, int]], *, captured_at: float | None = None,
                  interfaces: set[str] | None = None) -> list[dict[str, Any]]:
    """Persist samples and derive rates. `db` is a Database instance."""
    now = time.time() if captured_at is None else float(captured_at)
    results: list[dict[str, Any]] = []
    for name, values in sorted(counters.items()):
        if name == "lo" or (interfaces is not None and name not in interfaces):
            continue
        result = db.record_interface_sample(name, int(values["rx_bytes"]), int(values["tx_bytes"]), now)
        result["rx"] = _human_bytes(result["rx_delta_bytes"])
        result["tx"] = _human_bytes(result["tx_delta_bytes"])
        results.append(result)
    return results
