from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.lead_gen.dedup import LOCAL_HINTS

WEB_OPERATORS = ("site:", "inurl:", "intitle:", "filetype:", "intext:")


@dataclass(frozen=True)
class PlannedSearch:
    engine: str
    query: str


def is_web_operator_query(query: str) -> bool:
    lower = query.lower()
    return any(op in lower for op in WEB_OPERATORS)


def is_maps_friendly_query(query: str) -> bool:
    if is_web_operator_query(query):
        return False
    if "[" in query or "]" in query:
        return False
    if "-site:" in query.lower():
        return False
    if re.search(r"\bpowered by\b", query, re.IGNORECASE):
        return False
    return True


def detect_lead_profile(*, target_niche: str, service_type: str) -> str:
    combined = f"{target_niche} {service_type}".lower()
    if any(hint in combined for hint in LOCAL_HINTS):
        return "local"
    return "b2b"


def classify_queries(queries: list[str]) -> tuple[list[str], list[str]]:
    maps_queries: list[str] = []
    organic_queries: list[str] = []
    for raw in queries:
        query = raw.strip()
        if not query:
            continue
        if is_maps_friendly_query(query):
            maps_queries.append(query)
        else:
            organic_queries.append(query)
    return maps_queries, organic_queries


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item.strip())
    return out


def _fallback_maps_query(*, target_niche: str, target_location: str) -> str:
    niche = target_niche.strip() or "local business"
    location = target_location.strip() or ""
    return f"{niche} {location}".strip()


def _fallback_organic_query(*, target_niche: str, target_location: str) -> str:
    niche = target_niche.strip() or "company"
    location = target_location.strip() or ""
    return f"{niche} company {location}".strip()


def _pick_first(items: list[str], *, fallback: str) -> str:
    for item in items:
        cleaned = item.strip()
        if cleaned:
            return cleaned
    return fallback


def plan_lead_gen_searches(
    *,
    target_niche: str,
    target_location: str,
    service_type: str,
    maps_queries: list[str],
    organic_queries: list[str],
    search_queries: list[str],
    dual_source: bool = True,
    max_legacy_queries: int = 1,
) -> list[PlannedSearch]:
    maps_pool = _dedupe_preserve(maps_queries)
    organic_pool = _dedupe_preserve(organic_queries)
    legacy_pool = _dedupe_preserve(search_queries)

    if not maps_pool and not organic_pool and legacy_pool:
        auto_maps, auto_organic = classify_queries(legacy_pool)
        maps_pool = auto_maps
        organic_pool = auto_organic

    maps_fallback = _fallback_maps_query(target_niche=target_niche, target_location=target_location)
    organic_fallback = _fallback_organic_query(
        target_niche=target_niche, target_location=target_location
    )

    if dual_source:
        maps_query = _pick_first(
            [q for q in maps_pool if is_maps_friendly_query(q)],
            fallback=maps_fallback,
        )
        organic_candidates = organic_pool + [q for q in legacy_pool if is_web_operator_query(q)]
        organic_query = _pick_first(organic_candidates, fallback="")
        if not organic_query:
            organic_query = _pick_first(
                organic_pool,
                fallback=_pick_first(
                    [q for q in legacy_pool if not is_maps_friendly_query(q)],
                    fallback=organic_fallback,
                ),
            )
        if not organic_query:
            organic_query = organic_fallback
        return [
            PlannedSearch(engine="maps", query=maps_query),
            PlannedSearch(engine="organic", query=organic_query),
        ]

    planned: list[PlannedSearch] = []
    profile = detect_lead_profile(target_niche=target_niche, service_type=service_type)
    for query in legacy_pool[:max_legacy_queries]:
        if is_maps_friendly_query(query) and profile == "local":
            engine = "maps"
        else:
            engine = "organic"
        planned.append(PlannedSearch(engine=engine, query=query))
    if not planned:
        planned.append(
            PlannedSearch(
                engine="maps" if profile == "local" else "organic",
                query=maps_fallback if profile == "local" else organic_fallback,
            )
        )
    return planned
