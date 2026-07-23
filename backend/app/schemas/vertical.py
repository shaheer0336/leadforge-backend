from __future__ import annotations

from pydantic import BaseModel, Field


class CreateVerticalInput(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    skills: str = Field(min_length=1, max_length=5000)
    service_type: str = Field(min_length=1, max_length=500)
    target_location: str = Field(min_length=1, max_length=500)
    target_niche: str = Field(min_length=1, max_length=500)


class VerticalOut(BaseModel):
    id: str
    client_id: str
    name: str | None
    skills: str
    service_type: str
    target_location: str
    target_niche: str
    created_at: str
    updated_at: str
    has_strategy: bool = False


class LocationSuggestion(BaseModel):
    display_name: str
    lat: str
    lon: str
    place_id: str
