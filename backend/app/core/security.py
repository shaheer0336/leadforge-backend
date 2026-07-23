from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import settings


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str) -> str:
    return bcrypt.hashpw(otp.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_otp(plain_otp: str, hashed_otp: str) -> bool:
    return bcrypt.checkpw(
        plain_otp.encode("utf-8"),
        hashed_otp.encode("ascii"),
    )


def otp_expiry_timestamp() -> datetime:
    return datetime.now(UTC) + timedelta(minutes=settings.otp_expire_minutes)


def create_access_token(payload: dict[str, Any]) -> tuple[str, str, datetime]:
    now = datetime.now(UTC)
    expire_at = now + timedelta(minutes=settings.jwt_expire_minutes)
    jwt_id = secrets.token_urlsafe(24)
    to_encode = {
        **payload,
        "jti": jwt_id,
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    token = jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jwt_id, expire_at


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
