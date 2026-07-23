from __future__ import annotations

import re
from urllib.parse import urlparse

from app.services.lead_gen.types import DiscoveredRow, VerticalContext

BLOCKED_EMAIL_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "do-not-reply@")

LOCAL_HINTS = (
    "clinic",
    "dental",
    "restaurant",
    "cafe",
    "salon",
    "shop",
    "store",
    "hotel",
    "gym",
    "spa",
    "retail",
    "plumber",
    "electrician",
)

BLOCKED_DOMAINS = frozenset(
    {
        "facebook.com",
        "instagram.com",
        "linkedin.com",
        "twitter.com",
        "x.com",
        "yelp.com",
        "tripadvisor.com",
        "wikipedia.org",
        "youtube.com",
        "tiktok.com",
        "pinterest.com",
        "yellowpages.com",
        "bbb.org",
        "google.com",
        "maps.google.com",
    }
)


def normalize_domain(raw: str | None) -> str | None:
    if not raw or not str(raw).strip():
        return None
    value = str(raw).strip().lower()
    if "@" in value:
        value = value.split("@", 1)[1]
    if value.startswith("http://") or value.startswith("https://"):
        parsed = urlparse(value)
        value = parsed.netloc or parsed.path
    if value.startswith("www."):
        value = value[4:]
    value = value.split("/", 1)[0].strip()
    return value or None


def normalize_email(raw: str | None) -> str | None:
    if not raw or not str(raw).strip():
        return None
    email = str(raw).strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return None
    if any(email.startswith(prefix) for prefix in BLOCKED_EMAIL_PREFIXES):
        return None
    return email


def is_blocked_domain(domain: str | None) -> bool:
    if not domain:
        return False
    d = domain.lower()
    if d in BLOCKED_DOMAINS:
        return True
    return any(d.endswith(f".{blocked}") for blocked in BLOCKED_DOMAINS)


def pick_search_engine(vertical: VerticalContext, query: str) -> str:
    combined = f"{vertical.target_niche} {vertical.service_type} {query}".lower()
    if any(hint in combined for hint in LOCAL_HINTS):
        return "maps"
    return "organic"


def discovered_identity_key(row: DiscoveredRow) -> str:
    if row.place_id:
        return f"place:{row.place_id}"
    name = row.company_name.strip().lower()
    phone = (row.phone or "").strip()
    if phone:
        return f"name_phone:{name}|{phone}"
    loc = (row.location or "").strip().lower()
    return f"name_loc:{name}|{loc}"
