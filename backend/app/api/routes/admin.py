from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps.auth import require_admin
from app.schemas.auth import CurrentUser
from app.schemas.admin import (
    AdminClientOutput,
    AdminClientOverviewOutput,
    AdminCreateClientInput,
    AdminCreateClientOutput,
    AdminUpdateClientInput,
)
from app.services.admin_service import (
    activate_client,
    client_overview,
    create_client,
    deactivate_client,
    get_client,
    global_overview,
    list_clients,
    permanently_delete_client,
    update_client,
)

router = APIRouter(prefix="/admin")


@router.post("/clients", response_model=AdminCreateClientOutput)
def create_client_route(
    payload: AdminCreateClientInput,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminCreateClientOutput:
    return AdminCreateClientOutput(**create_client(payload.model_dump()))


@router.get("/clients", response_model=list[AdminClientOutput])
def list_clients_route(_: Annotated[CurrentUser, Depends(require_admin)]) -> list[AdminClientOutput]:
    return [AdminClientOutput(**row) for row in list_clients()]


@router.get("/clients/{client_id}", response_model=AdminClientOutput)
def get_client_route(
    client_id: str,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminClientOutput:
    return AdminClientOutput(**get_client(client_id))


@router.patch("/clients/{client_id}", response_model=AdminClientOutput)
def update_client_route(
    client_id: str,
    payload: AdminUpdateClientInput,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminClientOutput:
    updates = payload.model_dump(exclude_none=True)
    return AdminClientOutput(**update_client(client_id, updates))


@router.patch("/clients/{client_id}/deactivate", response_model=AdminClientOutput)
def deactivate_client_route(
    client_id: str,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminClientOutput:
    return AdminClientOutput(**deactivate_client(client_id))


@router.patch("/clients/{client_id}/activate", response_model=AdminClientOutput)
def activate_client_route(
    client_id: str,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminClientOutput:
    return AdminClientOutput(**activate_client(client_id))


@router.delete("/clients/{client_id}")
def permanently_delete_client_route(
    client_id: str,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> dict[str, str]:
    permanently_delete_client(client_id)
    return {"status": "deleted", "client_id": client_id}


@router.get("/overview")
def global_overview_route(_: Annotated[CurrentUser, Depends(require_admin)]) -> dict:
    return global_overview()


@router.get("/clients/{client_id}/overview", response_model=AdminClientOverviewOutput)
def client_overview_route(
    client_id: str,
    _: Annotated[CurrentUser, Depends(require_admin)],
) -> AdminClientOverviewOutput:
    return AdminClientOverviewOutput(**client_overview(client_id))
