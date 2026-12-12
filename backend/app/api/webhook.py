import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import constants
from app.core.config import Settings, get_settings
from app.db import repository
from app.db.session import get_db_session
from app.schemas.webhook import WebhookAckResponse, WebhookTelemetryInput

router = APIRouter(prefix="/api/iot", tags=["iot"])


@router.post("/webhook", response_model=WebhookAckResponse)
async def receive_telemetry_webhook(
    payload: WebhookTelemetryInput,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    webhook_secret: Annotated[str | None, Header(alias=constants.WEBHOOK_SECRET_HEADER)] = None,
) -> WebhookAckResponse:
    if not webhook_secret or not hmac.compare_digest(webhook_secret, settings.iot_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret")

    updated = await repository.ingest_telemetry(session, payload)
    return WebhookAckResponse(status="ok", updated_slots=updated)
