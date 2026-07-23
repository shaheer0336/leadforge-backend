from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_otp,
    hash_otp,
    otp_expiry_timestamp,
    verify_otp,
)
from app.schemas.auth import UserRole
from app.services.email_service import (
    EmailConfigurationError,
    EmailSendError,
    public_email_error_message,
    send_login_otp_email,
)
from app.services.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


def _serialize_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _get_user_by_email(email: str) -> dict[str, Any]:
    client = get_supabase_client()
    result = (
        client.table("users")
        .select("id,email,role,client_id,is_active")
        .eq("email", email)
        .limit(1)
        .execute()
    )
    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    user = result.data[0]
    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is inactive.",
        )
    return user


def _ensure_otp_email_configured() -> None:
    if (
        not (settings.smtp_host or "").strip()
        or not (settings.smtp_user or "").strip()
        or not (settings.smtp_password or "")
        or not (settings.email_from or "").strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login email is not configured (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM).",
        )


def _rollback_otp_attempt(client: Any, attempt_id: str) -> None:
    try:
        client.table("otp_attempts").delete().eq("id", attempt_id).execute()
    except Exception:
        logger.exception("Failed to roll back otp_attempts row %s after email failure", attempt_id)


def request_otp(email: str, role: UserRole) -> dict[str, Any]:
    _ensure_otp_email_configured()

    user = _get_user_by_email(email)
    if user["role"] != role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role mismatch for provided email.",
        )

    otp = generate_otp()
    otp_hash = hash_otp(otp)
    expires_at = otp_expiry_timestamp()
    now = datetime.now(UTC)

    client = get_supabase_client()
    existing = (
        client.table("otp_attempts")
        .select("id")
        .eq("email", email)
        .eq("purpose", "login")
        .eq("is_verified", False)
        .limit(1)
        .execute()
    )

    payload = {
        "client_id": user.get("client_id"),
        "user_id": user["id"],
        "email": email,
        "otp_hash": otp_hash,
        "purpose": "login",
        "attempts": 0,
        "max_attempts": 5,
        "is_verified": False,
        "expires_at": _serialize_iso(expires_at),
        "verified_at": None,
        "updated_at": _serialize_iso(now),
    }

    if existing.data:
        attempt_id = str(existing.data[0]["id"])
        client.table("otp_attempts").update(payload).eq("id", attempt_id).execute()
    else:
        client.table("otp_attempts").insert(
            {
                **payload,
                "created_at": _serialize_iso(now),
            }
        ).execute()
        # Some supabase-py versions do not support insert().select(); fetch the row we just added.
        fetched = (
            client.table("otp_attempts")
            .select("id")
            .eq("email", email)
            .eq("user_id", user["id"])
            .eq("purpose", "login")
            .eq("is_verified", False)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if not fetched.data:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create login code. Try again.",
            )
        attempt_id = str(fetched.data[0]["id"])

    try:
        send_login_otp_email(email, otp)
    except EmailConfigurationError:
        _rollback_otp_attempt(client, attempt_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login email is not configured (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM).",
        ) from None
    except EmailSendError as exc:
        _rollback_otp_attempt(client, attempt_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=public_email_error_message(exc),
        ) from None

    return {
        "message": "Check your email for a 6-digit login code.",
        "expires_in_minutes": settings.otp_expire_minutes,
    }


def verify_login_otp(email: str, role: UserRole, otp: str) -> dict[str, Any]:
    user = _get_user_by_email(email)
    if user["role"] != role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role mismatch for provided email.",
        )

    client = get_supabase_client()
    otp_result = (
        client.table("otp_attempts")
        .select("id,otp_hash,attempts,max_attempts,expires_at,is_verified")
        .eq("email", email)
        .eq("user_id", user["id"])
        .eq("purpose", "login")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )

    if not otp_result.data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP not requested.")

    otp_row = otp_result.data[0]
    if otp_row["is_verified"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP already used.")

    if otp_row["attempts"] >= otp_row["max_attempts"]:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Max OTP attempts exceeded.")

    expires_at = datetime.fromisoformat(otp_row["expires_at"].replace("Z", "+00:00"))
    if datetime.now(UTC) > expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired.")

    if not verify_otp(otp, otp_row["otp_hash"]):
        client.table("otp_attempts").update(
            {
                "attempts": otp_row["attempts"] + 1,
                "updated_at": _serialize_iso(datetime.now(UTC)),
            }
        ).eq("id", otp_row["id"]).execute()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP.")

    client.table("otp_attempts").update(
        {
            "is_verified": True,
            "verified_at": _serialize_iso(datetime.now(UTC)),
            "updated_at": _serialize_iso(datetime.now(UTC)),
        }
    ).eq("id", otp_row["id"]).execute()

    token_payload = {
        "user_id": user["id"],
        "client_id": user.get("client_id"),
        "role": user["role"],
    }
    token, jwt_id, expires_at = create_access_token(token_payload)

    client.table("sessions").insert(
        {
            "client_id": user.get("client_id"),
            "user_id": user["id"],
            "jwt_id": jwt_id,
            "is_revoked": False,
            "expires_at": _serialize_iso(expires_at),
            "created_at": _serialize_iso(datetime.now(UTC)),
            "updated_at": _serialize_iso(datetime.now(UTC)),
        }
    ).execute()

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.jwt_expire_minutes,
        "user_id": user["id"],
        "client_id": user.get("client_id"),
        "role": user["role"],
    }
