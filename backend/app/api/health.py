from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.core.response import ApiResponse, success
from app.schemas.common import HealthData


router = APIRouter(tags=["health"])


@router.get("/health", response_model=ApiResponse[HealthData])
async def health(request: Request) -> ApiResponse:
    settings = request.app.state.settings
    return success(HealthData(status="ok", env=settings.app_env, version=__version__))

