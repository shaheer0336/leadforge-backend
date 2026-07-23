from __future__ import annotations

import re
import uuid
from typing import Any

from fastapi import HTTPException, status

from app.core.config import settings
from app.schemas.vertical import CreateVerticalInput, VerticalOut
from app.services.supabase_client import get_supabase_client

_TAG_RE = re.compile(r"<[^>]*>")


def sanitize_text(value: str, max_length: int) -> str:
    """Strip HTML-like tags, null bytes, and collapse whitespace (XSS-hardening for stored text)."""
    s = value.replace("\x00", "")
    s = _TAG_RE.sub("", s)
    s = " ".join(s.split())
    return s[:max_length].strip()


def count_verticals_for_client(client_id: str) -> int:
    sb = get_supabase_client()
    res = (
        sb.table("verticals")
        .select("id", count="exact")
        .eq("client_id", client_id)
        .execute()
    )
    if res.count is not None:
        return int(res.count)
    rows = (
        sb.table("verticals")
        .select("id")
        .eq("client_id", client_id)
        .limit(500)
        .execute()
    )
    return len(rows.data or [])


def _row_to_out(r: dict[str, Any]) -> VerticalOut:
    strategy_json = r.get("strategy_json")
    has_strategy = False
    if isinstance(strategy_json, dict):
        has_strategy = isinstance(strategy_json.get("content"), dict)
    return VerticalOut(
        id=str(r["id"]),
        client_id=str(r["client_id"]),
        name=r.get("name"),
        skills=r.get("skills") or "",
        service_type=r.get("service_type") or "",
        target_location=r.get("target_location") or "",
        target_niche=r.get("target_niche") or "",
        created_at=str(r["created_at"]),
        updated_at=str(r["updated_at"]),
        has_strategy=has_strategy,
    )


def list_verticals(client_id: str) -> list[VerticalOut]:
    sb = get_supabase_client()
    res = (
        sb.table("verticals")
        .select(
            "id,client_id,name,skills,service_type,target_location,target_niche,created_at,updated_at,strategy_json"
        )
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .execute()
    )
    return [_row_to_out(r) for r in (res.data or [])]


def create_vertical(client_id: str, user_id: str, payload: CreateVerticalInput) -> VerticalOut:
    if count_verticals_for_client(client_id) >= settings.max_verticals_per_client:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_verticals_per_client} verticals per organization.",
        )

    name_raw = payload.name
    name: str | None
    if name_raw is None or not str(name_raw).strip():
        name = None
    else:
        name = sanitize_text(str(name_raw), 200) or None

    skills = sanitize_text(payload.skills, 5000)
    service_type = sanitize_text(payload.service_type, 500)
    target_location = sanitize_text(payload.target_location, 500)
    target_niche = sanitize_text(payload.target_niche, 500)

    if not skills:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Skills cannot be empty.",
        )
    if not service_type or not target_location or not target_niche:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Service type, target market location, and niche are required.",
        )

    new_id = str(uuid.uuid4())
    sb = get_supabase_client()
    insert_row: dict[str, Any] = {
        "id": new_id,
        "client_id": client_id,
        "name": name,
        "skills": skills,
        "service_type": service_type,
        "target_location": target_location,
        "target_niche": target_niche,
        "created_by": user_id,
    }
    sb.table("verticals").insert(insert_row).execute()

    fetch = (
        sb.table("verticals")
        .select(
            "id,client_id,name,skills,service_type,target_location,target_niche,created_at,updated_at,strategy_json"
        )
        .eq("id", new_id)
        .limit(1)
        .execute()
    )
    if not fetch.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Vertical was created but could not be loaded.",
        )
    return _row_to_out(fetch.data[0])


def delete_vertical(client_id: str, vertical_id: str) -> None:
    sb = get_supabase_client()
    existing = (
        sb.table("verticals")
        .select("id")
        .eq("id", vertical_id)
        .eq("client_id", client_id)
        .limit(1)
        .execute()
    )
    if not existing.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vertical not found.")

    sb.table("verticals").delete().eq("id", vertical_id).eq("client_id", client_id).execute()
