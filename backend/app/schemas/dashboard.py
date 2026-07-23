from __future__ import annotations

from pydantic import BaseModel, Field


class LeadPipelineStats(BaseModel):
    """Aggregate counts for canonical (non-duplicate) leads only."""

    total_leads: int = Field(ge=0)
    hot_leads: int = Field(ge=0)
    approved: int = Field(ge=0)
    sent: int = Field(ge=0)
    replied: int = Field(ge=0)
    converted: int = Field(ge=0)


class VerticalQuickStats(BaseModel):
    id: str
    name: str | None
    skills: str
    service_type: str
    target_location: str
    target_niche: str
    created_at: str
    total_leads: int = Field(ge=0)
    hot_leads: int = Field(ge=0)


class ClientDashboardResponse(BaseModel):
    organization_name: str
    stats: LeadPipelineStats
    verticals: list[VerticalQuickStats]
