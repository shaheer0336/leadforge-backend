from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class SpikeVertical:
    """Minimal vertical input for the lead-gen spike."""

    name: str | None
    skills: str
    service_type: str
    target_location: str
    target_niche: str
    search_queries: list[str]


@dataclass
class SpikeLead:
    """One outreach-ready lead (email required)."""

    company_name: str
    contact_name: str | None
    email: str
    domain: str
    source: str
    location: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
