from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps.auth import require_client_tenant
from app.schemas.auth import CurrentUser
from app.schemas.dashboard import ClientDashboardResponse
from app.services.dashboard_service import get_client_dashboard

router = APIRouter(prefix="/client")


@router.get("/dashboard", response_model=ClientDashboardResponse)
def client_dashboard_route(
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> ClientDashboardResponse:
    client_id = current_user.client_id
    data = get_client_dashboard(client_id)
    return ClientDashboardResponse(**data)
