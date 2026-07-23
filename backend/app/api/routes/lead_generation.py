from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps.auth import require_client_tenant
from app.schemas.auth import CurrentUser
from app.schemas.lead import DiscoveredBusinessOut, JobOut, LeadOut, StartLeadGenResponse
from app.services.lead_generation_service import (
    create_lead_generation_job,
    get_job_for_client,
    get_latest_job,
    list_discovered,
    list_leads,
    schedule_lead_generation_job,
)

router = APIRouter(prefix="/client")


def _job_to_out(row: dict) -> JobOut:
    return JobOut(
        id=str(row["id"]),
        client_id=str(row["client_id"]),
        vertical_id=str(row["vertical_id"]) if row.get("vertical_id") else None,
        job_type=str(row.get("job_type") or "lead_generation"),
        status=str(row["status"]),
        leads_found=int(row.get("leads_found") or 0),
        leads_processed=int(row.get("leads_processed") or 0),
        error_message=row.get("error_message"),
        summary=row.get("summary") if isinstance(row.get("summary"), dict) else None,
        started_at=str(row["started_at"]) if row.get("started_at") else None,
        completed_at=str(row["completed_at"]) if row.get("completed_at") else None,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


@router.post(
    "/verticals/{vertical_id}/leads/generate",
    response_model=StartLeadGenResponse,
)
def start_lead_generation_route(
    vertical_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> StartLeadGenResponse:
    assert current_user.client_id is not None
    job_row = create_lead_generation_job(
        current_user.client_id,
        vertical_id,
        current_user.user_id,
    )
    job_id = str(job_row["id"])
    schedule_lead_generation_job(job_id, current_user.client_id, vertical_id)
    return StartLeadGenResponse(job=_job_to_out(job_row))


@router.get("/verticals/{vertical_id}/jobs/{job_id}", response_model=JobOut)
def get_job_route(
    vertical_id: str,
    job_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> JobOut:
    assert current_user.client_id is not None
    row = get_job_for_client(current_user.client_id, vertical_id, job_id)
    return _job_to_out(row)


@router.get("/verticals/{vertical_id}/jobs/latest", response_model=JobOut | None)
def get_latest_job_route(
    vertical_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> JobOut | None:
    assert current_user.client_id is not None
    row = get_latest_job(current_user.client_id, vertical_id)
    if not row:
        return None
    return _job_to_out(row)


@router.get("/leads/discovered", response_model=list[DiscoveredBusinessOut])
def list_discovered_route(
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
    vertical_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[DiscoveredBusinessOut]:
    assert current_user.client_id is not None
    rows = list_discovered(current_user.client_id, vertical_id, limit=limit)
    return [DiscoveredBusinessOut(**r) for r in rows]


@router.get("/leads", response_model=list[LeadOut])
def list_leads_route(
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
    vertical_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[LeadOut]:
    assert current_user.client_id is not None
    rows = list_leads(current_user.client_id, vertical_id, limit=limit)
    return [LeadOut(**r) for r in rows]
