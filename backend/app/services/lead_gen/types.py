from __future__ import annotations

from dataclasses import dataclass


@dataclass
class VerticalContext:
    vertical_id: str
    client_id: str
    name: str | None
    skills: str
    service_type: str
    target_location: str
    target_niche: str
    search_queries: list[str]
    maps_queries: list[str]
    organic_queries: list[str]
    lead_profile: str | None = None


@dataclass
class DiscoveredRow:
    company_name: str
    source: str
    search_query: str
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    domain: str | None = None
    website: str | None = None
    location: str | None = None
    rating: float | None = None
    place_id: str | None = None
