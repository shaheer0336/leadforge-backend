from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class AdminCreateClientInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=120)
    contact_email: EmailStr
    owner_full_name: str | None = Field(default=None, max_length=120)


class AdminUpdateClientInput(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=120)
    contact_email: EmailStr | None = None
    is_active: bool | None = None


class AdminClientOutput(BaseModel):
    id: str
    name: str
    slug: str | None
    contact_email: str | None
    is_active: bool
    created_at: str
    updated_at: str


class AdminCreateClientOutput(AdminClientOutput):
    welcome_email_sent: bool = False


class AdminClientOverviewOutput(BaseModel):
    client: AdminClientOutput
    total_verticals: int
    total_leads: int
    hot_leads: int
    verticals: list[dict]
    leads: list[dict]
