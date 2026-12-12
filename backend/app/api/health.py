from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db import repository
from app.db.session import get_db_session
from app.schemas.health import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse | JSONResponse:
    alive = await repository.check_db_alive(session)
    if alive:
        return HealthResponse(status="ok", database="connected", device_id=settings.emqx_device_id)

    payload = HealthResponse(
        status="error",
        database="disconnected",
        device_id=settings.emqx_device_id,
    )
    return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload.model_dump())
