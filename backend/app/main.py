from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx
import logging

from app.api.router import api_router
from app.core.config import settings

logger = logging.getLogger(__name__)


def _parse_cors_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(httpx.ConnectError)
async def upstream_connect_error_handler(_request: Request, _exc: httpx.ConnectError) -> JSONResponse:
    logger.exception("Upstream connection failed")
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Cannot reach the database. Check SUPABASE_URL, network connectivity, and DNS."
        },
    )


app.include_router(api_router, prefix="/api")