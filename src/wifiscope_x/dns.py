"""Privacy-first aggregate DNS analytics helpers."""
from __future__ import annotations

import csv
import re
from datetime import datetime, timezone

CATEGORY_SUFFIXES = {
    "social_media": ("facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "snapchat.com", "linkedin.com"),
    "video_streaming": ("youtube.com", "youtu.be", "netflix.com", "twitch.tv", "primevideo.com", "disneyplus.com"),
    "search_engines": ("google.com", "bing.com", "duckduckgo.com", "search.yahoo.com"),
    "gaming": ("steampowered.com", "steamcommunity.com", "epicgames.com", "xboxlive.com", "playstation.net"),
    "education": ("edu", "khanacademy.org", "coursera.org", "edx.org"),
    "software_development": ("github.com", "gitlab.com", "stackoverflow.com", "npmjs.com", "pypi.org"),
    "cloud_services": ("amazonaws.com", "cloudflare.com", "microsoft.com", "googleapis.com", "azure.com"),
    "advertisements": ("doubleclick.net", "googlesyndication.com", "adservice.google.com"),
    "online_shopping": ("amazon.com", "ebay.com", "etsy.com", "flipkart.com"),
}


def normalize_domain(domain: str) -> str:
    value = domain.strip().rstrip(".").lower()
    if not value or len(value) > 253 or ".." in value:
        raise ValueError("invalid domain name")
    value = value.encode("idna").decode("ascii")
    labels = value.split(".")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        raise ValueError("invalid domain name")
    return value


def categorize_domain(domain: str) -> str:
    name = normalize_domain(domain)
    for category, suffixes in CATEGORY_SUFFIXES.items():
        for suffix in suffixes:
            if suffix == "edu":
                if name.endswith(".edu"):
                    return category
            elif name == suffix or name.endswith("." + suffix):
                return category
    return "unknown"


def parse_pihole_csv_line(line: str) -> dict[str, str] | None:
    """Parse a common Pi-hole query-log CSV row without retaining a client address.

    Pi-hole formats vary by version; expected input is `timestamp,query,type,status[,client,...]`.
    """
    try:
        fields = [part.strip() for part in next(csv.reader([line]))]
    except (csv.Error, StopIteration):
        return None
    if len(fields) < 4:
        return None
    try:
        value = float(fields[0])
        occurred = datetime.fromtimestamp(value, timezone.utc).isoformat()
        domain = normalize_domain(fields[1])
    except (ValueError, OverflowError, OSError):
        return None
    status_text = fields[3].lower()
    blocked = "block" in status_text or "deny" in status_text
    status = "blocked" if blocked else ("failed" if any(tag in status_text for tag in ("fail", "nxdomain", "refused")) else "success")
    return {"domain": domain, "record_type": fields[2].upper() or "UNKNOWN", "status": status,
            "blocked": "true" if blocked else "false", "occurred_at": occurred, "source": "pihole_csv"}
