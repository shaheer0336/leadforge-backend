from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class StrategyContent(BaseModel):
    target_profile: list[str] = Field(min_length=3, max_length=12)
    buying_signals: list[str] = Field(min_length=3, max_length=12)
    search_queries: list[str] = Field(default_factory=list, max_length=12)
    maps_queries: list[str] = Field(default_factory=list, max_length=12)
    organic_queries: list[str] = Field(default_factory=list, max_length=12)
    lead_profile: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("lead_profile")
    @classmethod
    def normalize_lead_profile(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned in ("local", "b2b"):
            return cleaned
        return None


class StrategyMeta(BaseModel):
    model: str
    generated_at: str
    updated_at: str
    generator_version: str


class VerticalStrategyState(BaseModel):
    vertical_id: str
    vertical_name: str | None
    has_strategy: bool
    strategy: StrategyContent | None = None
    meta: StrategyMeta | None = None


class SaveStrategyInput(BaseModel):
    strategy: StrategyContent
