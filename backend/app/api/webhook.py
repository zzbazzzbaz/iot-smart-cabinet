from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import constants
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.schemas.webhook import WebhookAckResponse, WebhookTelemetryInput
from app.services import webhook as webhook_service
from app.services.exceptions import InvalidWebhookSecretError

router = APIRouter(prefix="/api/iot", tags=["iot"])


@router.post("/webhook", response_model=WebhookAckResponse)
async def receive_telemetry_webhook(
    payload: WebhookTelemetryInput,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    webhook_secret: Annotated[str | None, Header(alias=constants.WEBHOOK_SECRET_HEADER)] = None,
) -> WebhookAckResponse:
    try:
        return await webhook_service.handle_telemetry_webhook(
            session,
            payload=payload,
            provided_secret=webhook_secret,
            expected_secret=settings.iot_webhook_secret,
        )
    except InvalidWebhookSecretError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
