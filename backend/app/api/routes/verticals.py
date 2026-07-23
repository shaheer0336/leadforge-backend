from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps.auth import require_client_tenant
from app.schemas.auth import CurrentUser
from app.schemas.vertical import CreateVerticalInput, LocationSuggestion, VerticalOut
from app.services.nominatim_service import search_places
from app.services.vertical_service import create_vertical, delete_vertical, list_verticals

router = APIRouter(prefix="/client")


@router.get("/verticals", response_model=list[VerticalOut])
def list_verticals_route(
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> list[VerticalOut]:
    assert current_user.client_id is not None
    return list_verticals(current_user.client_id)


@router.post("/verticals", response_model=VerticalOut, status_code=status.HTTP_201_CREATED)
def create_vertical_route(
    payload: CreateVerticalInput,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> VerticalOut:
    assert current_user.client_id is not None
    return create_vertical(current_user.client_id, current_user.user_id, payload)


@router.delete("/verticals/{vertical_id}")
def delete_vertical_route(
    vertical_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> dict[str, str]:
    assert current_user.client_id is not None
    delete_vertical(current_user.client_id, vertical_id)
    return {"status": "deleted", "vertical_id": vertical_id}


@router.get("/location-search", response_model=list[LocationSuggestion])
def location_search_route(
    q: Annotated[str, Query(min_length=2, max_length=200)],
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> list[LocationSuggestion]:
    _ = current_user
    try:
        raw = search_places(q)
        return [LocationSuggestion(**item) for item in raw]
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Location search is temporarily unavailable.",
        ) from exc
