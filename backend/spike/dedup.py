from __future__ import annotations

import re
from urllib.parse import urlparse

from spike.types import SpikeLead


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
    return email


def dedup_key(domain: str | None, email: str | None) -> tuple[str, str] | None:
    d = normalize_domain(domain)
    e = normalize_email(email)
    if not d or not e:
        return None
    return (d, e)


def merge_unique_leads(leads: list[SpikeLead]) -> list[SpikeLead]:
    """In-memory dedup before save / enrichment (Decision A pre-DB)."""
    seen: set[tuple[str, str]] = set()
    out: list[SpikeLead] = []
    for lead in leads:
        key = dedup_key(lead.domain, lead.email)
        if key is None or key in seen:
            continue
        seen.add(key)
        out.append(lead)
    return out
