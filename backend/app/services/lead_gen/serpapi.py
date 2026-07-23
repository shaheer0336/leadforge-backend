from __future__ import annotations

import time
from typing import Any

import httpx

from app.services.lead_gen.dedup import is_blocked_domain, normalize_domain
from app.services.lead_gen.types import DiscoveredRow

SERPAPI_URL = "https://serpapi.com/search.json"


def _parse_rating(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        return round(float(raw), 1)
    except (TypeError, ValueError):
        return None


def fetch_maps_discovered(query: str, api_key: str) -> tuple[list[DiscoveredRow], dict[str, Any]]:
    if not api_key.strip():
        raise ValueError("SERPAPI_API_KEY is not configured.")

    params = {
        "engine": "google_maps",
        "q": query,
        "type": "search",
        "api_key": api_key.strip(),
    }
    meta: dict[str, Any] = {
        "engine": "google_maps",
        "query": query,
        "credits_used": 1,
        "raw_results": 0,
    }

    with httpx.Client(timeout=45.0) as client:
        response = client.get(SERPAPI_URL, params=params)
        response.raise_for_status()
        payload = response.json()

    if payload.get("error"):
        raise RuntimeError(f"SerpApi error: {payload.get('error')}")

    local_results = payload.get("local_results") or []
    if isinstance(local_results, dict):
        local_results = [local_results]
    meta["raw_results"] = len(local_results)

    rows: list[DiscoveredRow] = []
    for item in local_results:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        website_raw = item.get("website") or item.get("link")
        website = str(website_raw).strip() if website_raw else None
        domain = normalize_domain(website)
        if is_blocked_domain(domain):
            continue
        phone = item.get("phone")
        address = item.get("address")
        place_id = item.get("place_id") or item.get("data_id")
        rows.append(
            DiscoveredRow(
                company_name=title,
                source="serpapi_maps",
                search_query=query,
                phone=str(phone).strip() if phone else None,
                website=website,
                domain=domain,
                location=str(address).strip() if address else None,
                rating=_parse_rating(item.get("rating")),
                place_id=str(place_id).strip() if place_id else None,
            )
        )
        time.sleep(0.05)

    return rows, meta


def fetch_organic_discovered(query: str, api_key: str) -> tuple[list[DiscoveredRow], dict[str, Any]]:
    if not api_key.strip():
        raise ValueError("SERPAPI_API_KEY is not configured.")

    params = {
        "engine": "google",
        "q": query,
        "num": 20,
        "api_key": api_key.strip(),
    }
    meta: dict[str, Any] = {
        "engine": "google",
        "query": query,
        "credits_used": 1,
        "raw_results": 0,
    }

    with httpx.Client(timeout=45.0) as client:
        response = client.get(SERPAPI_URL, params=params)
        response.raise_for_status()
        payload = response.json()

    if payload.get("error"):
        raise RuntimeError(f"SerpApi error: {payload.get('error')}")

    organic = payload.get("organic_results") or []
    meta["raw_results"] = len(organic)

    rows: list[DiscoveredRow] = []
    for item in organic:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        link = item.get("link") or item.get("redirect_link")
        website = str(link).strip() if link else None
        domain = normalize_domain(website)
        if not title or is_blocked_domain(domain):
            continue
        snippet = item.get("snippet")
        rows.append(
            DiscoveredRow(
                company_name=title,
                source="serpapi_organic",
                search_query=query,
                website=website,
                domain=domain,
                location=str(snippet).strip()[:300] if snippet else None,
            )
        )
        time.sleep(0.05)

    return rows, meta
