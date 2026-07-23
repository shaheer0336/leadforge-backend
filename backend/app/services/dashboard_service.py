from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status

from app.services.supabase_client import get_supabase_client


def _canonical_leads(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Primary pipeline rows: exclude duplicate-flagged leads (Decision A)."""
    return [r for r in rows if not r.get("is_duplicate")]


def _compute_pipeline_stats(primary: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total_leads": len(primary),
        "hot_leads": sum(1 for r in primary if r.get("is_hot")),
        "approved": sum(1 for r in primary if r.get("status") == "approved"),
        "sent": sum(1 for r in primary if r.get("status") == "sent"),
        "replied": sum(1 for r in primary if r.get("status") == "replied"),
        "converted": sum(1 for r in primary if r.get("status") == "converted"),
    }


def get_client_dashboard(client_id: str) -> dict[str, Any]:
    sb = get_supabase_client()

    org = (
        sb.table("clients")
        .select("id,name,is_active")
        .eq("id", client_id)
        .limit(1)
        .execute()
    )
    if not org.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    org_row = org.data[0]
    if not org_row.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your organization is inactive.",
        )

    v_result = (
        sb.table("verticals")
        .select(
            "id,name,skills,service_type,target_location,target_niche,created_at",
        )
        .eq("client_id", client_id)
        .order("created_at", desc=True)
        .execute()
    )
    vertical_rows = v_result.data or []

    l_result = (
        sb.table("leads")
        .select("vertical_id,is_hot,status,is_duplicate")
        .eq("client_id", client_id)
        .execute()
    )
    lead_rows = l_result.data or []
    primary = _canonical_leads(lead_rows)
    pipeline = _compute_pipeline_stats(primary)

    vertical_summaries: list[dict[str, Any]] = []
    for v in vertical_rows:
        vid = v["id"]
        scoped = [r for r in primary if r.get("vertical_id") == vid]
        vertical_summaries.append(
            {
                "id": vid,
                "name": v.get("name"),
                "skills": v.get("skills") or "",
                "service_type": v.get("service_type") or "",
                "target_location": v.get("target_location") or "",
                "target_niche": v.get("target_niche") or "",
                "created_at": v["created_at"],
                "total_leads": len(scoped),
                "hot_leads": sum(1 for r in scoped if r.get("is_hot")),
            }
        )

    return {
        "organization_name": org_row.get("name") or "Your organization",
        "stats": pipeline,
        "verticals": vertical_summaries,
    }
