import hmac

from sqlalchemy.ext.asyncio import AsyncSession

from app.infra import repository
from app.schemas.webhook import WebhookAckResponse, WebhookTelemetryInput
from app.services.exceptions import InvalidWebhookSecretError


async def handle_telemetry_webhook(
    session: AsyncSession,
    *,
    payload: WebhookTelemetryInput,
    provided_secret: str | None,
    expected_secret: str,
) -> WebhookAckResponse:
    if not provided_secret or not hmac.compare_digest(provided_secret, expected_secret):
        raise InvalidWebhookSecretError("Invalid webhook secret")

    updated = await repository.ingest_telemetry(session, payload)
    return WebhookAckResponse(status="ok", updated_slots=updated)
