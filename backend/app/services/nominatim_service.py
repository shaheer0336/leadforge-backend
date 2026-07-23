from __future__ import annotations

import httpx

from app.core.config import settings

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"


def search_places(query: str, *, limit: int = 5) -> list[dict[str, str]]:
    """
    Server-side Nominatim search. Callers must enforce client auth and reasonable rate limits;
    the frontend should debounce. User-Agent is required by Nominatim usage policy.
    """
    q = query.strip()
    if len(q) < 2:
        return []
    params = {
        "q": q,
        "format": "json",
        "limit": str(max(1, min(limit, 10))),
        "addressdetails": "0",
    }
    headers = {"User-Agent": settings.nominatim_user_agent}
    with httpx.Client(timeout=10.0) as client:
        response = client.get(NOMINATIM_SEARCH_URL, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
    out: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        osm_id = item.get("osm_id")
        osm_type = item.get("osm_type") or ""
        place_id = f"{osm_type}:{osm_id}" if osm_id is not None else str(item.get("place_id", ""))
        out.append(
            {
                "display_name": str(item.get("display_name", "")).strip() or q,
                "lat": str(item.get("lat", "")),
                "lon": str(item.get("lon", "")),
                "place_id": place_id,
            }
        )
    return out
