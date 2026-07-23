from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status

from app.services.email_service import (
    EmailConfigurationError,
    EmailSendError,
    send_client_welcome_email,
)
from app.services.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _map_client_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "slug": row.get("slug"),
        "contact_email": row.get("contact_email"),
        "is_active": row.get("is_active", True),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_client(payload: dict[str, Any]) -> dict[str, Any]:
    client = get_supabase_client()
    now = _now_iso()

    client_insert = (
        client.table("clients")
        .insert(
            {
                "name": payload["name"],
                "slug": payload.get("slug"),
                "contact_email": payload["contact_email"],
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        )
        .execute()
    )
    if not client_insert.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Could not create client: this email or slug may already exist. "
                "Activate the existing client or permanently delete it first."
            ),
        )

    created_client = client_insert.data[0]
    client_id = str(created_client["id"])

    # Create the primary client user account (role=client).
    user_insert = client.table("users").insert(
        {
            "email": payload["contact_email"],
            "full_name": payload.get("owner_full_name"),
            "role": "client",
            "client_id": created_client["id"],
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    ).execute()
    if not user_insert.data:
        client.table("clients").delete().eq("id", client_id).execute()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Could not create client user: this email may already be registered. "
                "No invitation email was sent."
            ),
        )

    result = _map_client_row(created_client)
    welcome_email_sent = False
    try:
        send_client_welcome_email(
            to_email=str(payload["contact_email"]),
            client_name=str(payload["name"]),
            owner_full_name=payload.get("owner_full_name"),
        )
        welcome_email_sent = True
    except (EmailConfigurationError, EmailSendError) as exc:
        logger.warning(
            "Welcome email failed for client %s (%s): %s",
            client_id,
            payload.get("contact_email"),
            exc,
        )

    result["welcome_email_sent"] = welcome_email_sent
    return result


def list_clients() -> list[dict[str, Any]]:
    client = get_supabase_client()
    result = (
        client.table("clients")
        .select("id,name,slug,contact_email,is_active,created_at,updated_at")
        .order("created_at", desc=True)
        .execute()
    )
    return [_map_client_row(row) for row in (result.data or [])]


def get_client(client_id: str) -> dict[str, Any]:
    client = get_supabase_client()
    result = (
        client.table("clients")
        .select("id,name,slug,contact_email,is_active,created_at,updated_at")
        .eq("id", client_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")
    return _map_client_row(result.data[0])


def update_client(client_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not payload:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No update fields provided.")

    client = get_supabase_client()
    updated = (
        client.table("clients")
        .update({**payload, "updated_at": _now_iso()})
        .eq("id", client_id)
        .execute()
    )
    if not updated.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")
    return _map_client_row(updated.data[0])


def deactivate_client(client_id: str) -> dict[str, Any]:
    row = update_client(client_id, {"is_active": False})
    sb = get_supabase_client()
    sb.table("users").update({"is_active": False, "updated_at": _now_iso()}).eq("client_id", client_id).execute()
    return row


def activate_client(client_id: str) -> dict[str, Any]:
    row = update_client(client_id, {"is_active": True})
    sb = get_supabase_client()
    sb.table("users").update({"is_active": True, "updated_at": _now_iso()}).eq("client_id", client_id).execute()
    return row


def permanently_delete_client(client_id: str) -> None:
    """Remove client org and tenant users so contact_email / user email can be reused."""
    get_client(client_id)
    sb = get_supabase_client()
    sb.table("users").delete().eq("client_id", client_id).execute()
    # Some supabase-py versions do not support delete().select().
    sb.table("clients").delete().eq("id", client_id).execute()
    check = (
        sb.table("clients")
        .select("id")
        .eq("id", client_id)
        .limit(1)
        .execute()
    )
    if check.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Client still exists after delete. Check database constraints.",
        )


def client_overview(client_id: str) -> dict[str, Any]:
    current_client = get_client(client_id)
    client = get_supabase_client()

    verticals_result = (
        client.table("verticals")
        .select("id,name,skills,service_type,target_location,target_niche,created_at")
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .execute()
    )
    leads_result = (
        client.table("leads")
        .select("id,company_name,email,score,confidence,is_hot,status,reason,created_at")
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    verticals = verticals_result.data or []
    leads = leads_result.data or []
    hot_leads = len([lead for lead in leads if lead.get("is_hot")])

    return {
        "client": current_client,
        "total_verticals": len(verticals),
        "total_leads": len(leads),
        "hot_leads": hot_leads,
        "verticals": verticals,
        "leads": leads,
    }


def global_overview() -> dict[str, Any]:
    clients = list_clients()
    client = get_supabase_client()

    verticals = client.table("verticals").select("id,client_id").execute().data or []
    leads = client.table("leads").select("id,client_id,is_hot").execute().data or []

    by_client: dict[str, dict[str, int]] = {}
    for c in clients:
        by_client[c["id"]] = {"total_verticals": 0, "total_leads": 0, "hot_leads": 0}

    for v in verticals:
        cid = v["client_id"]
        if cid in by_client:
            by_client[cid]["total_verticals"] += 1

    for lead in leads:
        cid = lead["client_id"]
        if cid in by_client:
            by_client[cid]["total_leads"] += 1
            if lead.get("is_hot"):
                by_client[cid]["hot_leads"] += 1

    return {
        "clients": [
            {
                **c,
                **by_client[c["id"]],
            }
            for c in clients
        ]
    }
