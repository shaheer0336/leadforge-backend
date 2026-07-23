from __future__ import annotations

import time
from typing import Any

import httpx

from spike.dedup import merge_unique_leads, normalize_domain, normalize_email
from spike.serpapi_local import SPIKE_MIN_LEADS
from spike.types import SpikeLead, SpikeVertical
from spike.website_scrape import find_email_on_website

SERPAPI_URL = "https://serpapi.com/search.json"


def _build_google_query(vertical: SpikeVertical) -> str:
    if vertical.search_queries:
        return vertical.search_queries[0]
    return f"{vertical.target_niche} {vertical.target_location}".strip()


def fetch_b2b_leads_serpapi(
    vertical: SpikeVertical,
    api_key: str,
) -> tuple[list[SpikeLead], dict[str, Any]]:
    """
    B2B fallback when Apollo API is unavailable on free tier.
    One SerpApi Google search (1 credit) + website scrape for emails.
    """
    if not api_key.strip():
        raise ValueError("SERPAPI_API_KEY is not configured.")

    query = _build_google_query(vertical)
    params = {
        "engine": "google",
        "q": query,
        "num": 20,
        "api_key": api_key.strip(),
    }

    meta: dict[str, Any] = {
        "source": "serpapi_google",
        "query": query,
        "credits_used": 1,
        "raw_results": 0,
        "with_domain": 0,
        "with_email": 0,
        "skipped_no_domain": 0,
        "skipped_no_email": 0,
        "note": "Apollo free plan blocks people/company search API; using SerpApi Google fallback.",
    }

    with httpx.Client(timeout=45.0) as client:
        response = client.get(SERPAPI_URL, params=params)
        response.raise_for_status()
        payload = response.json()

    if payload.get("error"):
        raise RuntimeError(f"SerpApi error: {payload.get('error')}")

    organic = payload.get("organic_results") or []
    meta["raw_results"] = len(organic)

    candidates: list[SpikeLead] = []
    seen_domains: set[str] = set()

    for item in organic:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        link = item.get("link") or item.get("redirect_link")
        domain = normalize_domain(str(link) if link else None)
        if not title or not domain:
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
                company_name=title,
                contact_name=None,
                email=normalized_email,
                domain=domain,
                source="serpapi_google+website_scrape",
            )
        )
        meta["with_email"] += 1
        if len(candidates) >= SPIKE_MIN_LEADS:
            break
        time.sleep(0.3)

    return merge_unique_leads(candidates), meta
