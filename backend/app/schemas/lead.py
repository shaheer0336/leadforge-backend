from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class JobOut(BaseModel):
    id: str
    client_id: str
    vertical_id: str | None
    job_type: str
    status: str
    leads_found: int
    leads_processed: int
    error_message: str | None = None
    summary: dict[str, Any] | None = None
    started_at: str | None = None
    completed_at: str | None = None
    created_at: str
    updated_at: str


class DiscoveredBusinessOut(BaseModel):
    id: str
    vertical_id: str | None
    job_id: str
    company_name: str
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    domain: str | None = None
    website: str | None = None
    location: str | None = None
    rating: float | None = None
    place_id: str | None = None
    source: str
    search_query: str | None = None
    promoted_to_lead_id: str | None = None
    created_at: str


class LeadOut(BaseModel):
    id: str
    vertical_id: str | None
    company_name: str
    contact_name: str | None = None
    email: str
    phone: str | None = None
    domain: str | None = None
    website: str | None = None
    location: str | None = None
    rating: float | None = None
    place_id: str | None = None
    source: str | None = None
    status: str
    is_hot: bool = False
    score: int | None = None
    confidence: str | None = None
    created_at: str


class StartLeadGenResponse(BaseModel):
    job: JobOut
    message: str = Field(default="Lead generation started.")
