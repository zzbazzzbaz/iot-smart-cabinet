import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.emqx import EmqxClient, EmqxPublishError, get_emqx_client
from app.core.config import Settings, get_settings
from app.db import repository
from app.db.session import get_db_session
from app.schemas.command import CommandCreateRequest, CommandLogRead
from app.schemas.slot import SlotRead, TelemetryPointRead

router = APIRouter(prefix="/api/slots", tags=["slots"])


@router.get("", response_model=list[SlotRead])
async def get_slots(session: Annotated[AsyncSession, Depends(get_db_session)]) -> list[SlotRead]:
    slots = await repository.list_slots(session)
    return [SlotRead.from_model(slot) for slot in slots]


@router.get("/{slot_no}/history", response_model=list[TelemetryPointRead])
async def get_slot_history(
    slot_no: int,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TelemetryPointRead]:
    slot = await repository.get_slot(session, slot_no)
    if slot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Slot {slot_no} not found")

    rows = await repository.list_slot_history(session, slot_no=slot_no, limit=limit)
    return [TelemetryPointRead.model_validate(row) for row in rows]


@router.post("/{slot_no}/command", response_model=CommandLogRead)
async def send_slot_command(
    slot_no: int,
    body: CommandCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    emqx_client: Annotated[EmqxClient, Depends(get_emqx_client)],
) -> CommandLogRead:
    slot = await repository.get_slot(session, slot_no)
    if slot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Slot {slot_no} not found")

    cmd_id = uuid.uuid4()
    try:
        publish_status = await emqx_client.publish_command(
            device_id=settings.emqx_device_id,
            cmd_id=str(cmd_id),
            slot_no=slot_no,
            action=body.action,
        )
    except EmqxPublishError as exc:
        await repository.record_command(
            session,
            cmd_id=cmd_id,
            device_id=settings.emqx_device_id,
            slot_no=slot_no,
            action=body.action,
            source=body.source,
            status="failed",
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to publish command to MQTT broker",
        ) from exc

    log = await repository.record_command(
        session,
        cmd_id=cmd_id,
        device_id=settings.emqx_device_id,
        slot_no=slot_no,
        action=body.action,
        source=body.source,
        status=publish_status,
    )
    return CommandLogRead.model_validate(log)
