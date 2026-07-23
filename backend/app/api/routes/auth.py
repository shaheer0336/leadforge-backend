from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps.auth import get_current_user, require_admin, require_client
from app.schemas.auth import CurrentUser, RequestOtpInput, RequestOtpOutput, VerifyOtpInput, VerifyOtpOutput
from app.services.auth_service import request_otp, verify_login_otp

router = APIRouter(prefix="/auth")


@router.post("/request-otp", response_model=RequestOtpOutput)
def request_otp_route(payload: RequestOtpInput) -> RequestOtpOutput:
    result = request_otp(payload.email, payload.role)
    return RequestOtpOutput(**result)


@router.post("/verify-otp", response_model=VerifyOtpOutput)
def verify_otp_route(payload: VerifyOtpInput) -> VerifyOtpOutput:
    result = verify_login_otp(payload.email, payload.role, payload.otp)
    return VerifyOtpOutput(**result)


@router.get("/me", response_model=CurrentUser)
def me_route(current_user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    return current_user


@router.get("/admin/ping")
def admin_ping_route(current_user: Annotated[CurrentUser, Depends(require_admin)]) -> dict[str, str]:
    return {"message": f"admin-ok:{current_user.user_id}"}


@router.get("/client/ping")
def client_ping_route(current_user: Annotated[CurrentUser, Depends(require_client)]) -> dict[str, str]:
    return {"message": f"client-ok:{current_user.user_id}"}
