from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field


UserRole = Literal["admin", "client"]


class RequestOtpInput(BaseModel):
    email: EmailStr
    role: UserRole


class RequestOtpOutput(BaseModel):
    message: str
    expires_in_minutes: int


class VerifyOtpInput(BaseModel):
    email: EmailStr
    role: UserRole
    otp: str = Field(min_length=6, max_length=6)


class VerifyOtpOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user_id: str
    client_id: str | None
    role: UserRole


class CurrentUser(BaseModel):
    user_id: str
    client_id: str | None
    role: UserRole
