from __future__ import annotations

import httpx

from app.services.lead_gen.dedup import normalize_domain, normalize_email


def find_email_hunter(domain: str, api_key: str) -> str | None:
    if not domain or not api_key.strip():
        return None
    params = {
        "domain": normalize_domain(domain) or domain,
        "api_key": api_key.strip(),
        "limit": 5,
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.get("https://api.hunter.io/v2/domain-search", params=params)
            if response.status_code >= 400:
                return None
            payload = response.json()
    except httpx.HTTPError:
        return None

    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    emails = data.get("emails")
    if not isinstance(emails, list):
        return None
    for item in emails:
        if not isinstance(item, dict):
            continue
        value = normalize_email(str(item.get("value") or ""))
        if value:
            return value
    return None
