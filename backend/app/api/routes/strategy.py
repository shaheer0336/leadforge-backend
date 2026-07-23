from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps.auth import require_client_tenant
from app.schemas.auth import CurrentUser
from app.schemas.strategy import SaveStrategyInput, VerticalStrategyState
from app.services.strategy_service import generate_strategy, get_strategy_state, save_strategy

router = APIRouter(prefix="/client/verticals")


@router.get("/{vertical_id}/strategy", response_model=VerticalStrategyState)
def get_vertical_strategy_route(
    vertical_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> VerticalStrategyState:
    assert current_user.client_id is not None
    return get_strategy_state(current_user.client_id, vertical_id)


@router.post("/{vertical_id}/strategy/generate", response_model=VerticalStrategyState)
def generate_vertical_strategy_route(
    vertical_id: str,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> VerticalStrategyState:
    assert current_user.client_id is not None
    return generate_strategy(current_user.client_id, vertical_id)


@router.put(
    "/{vertical_id}/strategy",
    response_model=VerticalStrategyState,
    status_code=status.HTTP_200_OK,
)
def save_vertical_strategy_route(
    vertical_id: str,
    payload: SaveStrategyInput,
    current_user: Annotated[CurrentUser, Depends(require_client_tenant)],
) -> VerticalStrategyState:
    assert current_user.client_id is not None
    return save_strategy(
        client_id=current_user.client_id,
        user_id=current_user.user_id,
        vertical_id=vertical_id,
        content=payload.strategy,
    )

