from __future__ import annotations

import time
from typing import Any

import httpx

from spike.dedup import merge_unique_leads, normalize_domain, normalize_email
from spike.types import SpikeLead, SpikeVertical
from spike.website_scrape import find_email_on_website

SERPAPI_URL = "https://serpapi.com/search.json"
SPIKE_MIN_LEADS = 5


def _build_maps_query(vertical: SpikeVertical) -> str:
    if vertical.search_queries:
        return vertical.search_queries[0]
    return f"{vertical.target_niche} {vertical.target_location}".strip()


def _parse_local_result(item: dict[str, Any]) -> tuple[str, str | None, str | None]:
    title = str(item.get("title") or "").strip()
    website = item.get("website") or item.get("link")
    domain = normalize_domain(str(website) if website else None)
    address = item.get("address")
    location = str(address).strip() if address else None
    return title, domain, location


def fetch_maps_leads(vertical: SpikeVertical, api_key: str) -> tuple[list[SpikeLead], dict[str, Any]]:
    """
    One SerpApi Google Maps call (1 credit) → up to ~20 businesses.
    Email via website scrape fallback (Decision B). Email required to include lead.
    """
    if not api_key.strip():
        raise ValueError("SERPAPI_API_KEY is not configured.")

    query = _build_maps_query(vertical)
    params = {
        "engine": "google_maps",
        "q": query,
        "type": "search",
        "api_key": api_key.strip(),
    }

    meta: dict[str, Any] = {
        "source": "serpapi",
        "query": query,
        "credits_used": 1,
        "raw_businesses": 0,
        "with_domain": 0,
        "with_email": 0,
        "skipped_no_domain": 0,
        "skipped_no_email": 0,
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
    meta["raw_businesses"] = len(local_results)

    candidates: list[SpikeLead] = []
    seen_domains: set[str] = set()

    for item in local_results:
        if not isinstance(item, dict):
            continue
        company_name, domain, location = _parse_local_result(item)
        if not company_name:
            continue
        if not domain:
            meta["skipped_no_domain"] += 1
            continue
        if domain in seen_domains:
            continue
        seen_domains.add(domain)
        meta["with_domain"] += 1

        email = find_email_on_website(domain)
        if not email:
            meta["skipped_no_email"] += 1
            continue

        normalized_email = normalize_email(email)
        if not normalized_email:
            meta["skipped_no_email"] += 1
            continue

        candidates.append(
            SpikeLead(
                company_name=company_name,
                contact_name=None,
                email=normalized_email,
                domain=domain,
                source="serpapi+website_scrape",
                location=location,
            )
        )
        meta["with_email"] += 1
        if len(candidates) >= SPIKE_MIN_LEADS:
            break
        time.sleep(0.3)

    return merge_unique_leads(candidates), meta


# Backward-compatible alias
fetch_local_leads = fetch_maps_leads
