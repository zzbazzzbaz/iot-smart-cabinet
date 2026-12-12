import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.infra import repository
from app.infra.emqx import EmqxClient, EmqxPublishError
from app.schemas.command import CommandCreateRequest, CommandLogRead
from app.schemas.slot import SlotRead, TelemetryPointRead
from app.services.exceptions import CommandDispatchError, SlotNotFoundError


async def list_slots(session: AsyncSession) -> list[SlotRead]:
    slots = await repository.list_slots(session)
    return [SlotRead.from_model(slot) for slot in slots]


async def get_slot_history(
    session: AsyncSession,
    *,
    slot_no: int,
    limit: int,
) -> list[TelemetryPointRead]:
    slot = await repository.get_slot(session, slot_no)
    if slot is None:
        raise SlotNotFoundError(slot_no)

    rows = await repository.list_slot_history(session, slot_no=slot_no, limit=limit)
    return [TelemetryPointRead.model_validate(row) for row in rows]


async def dispatch_slot_command(
    session: AsyncSession,
    *,
    slot_no: int,
    body: CommandCreateRequest,
    device_id: str,
    emqx_client: EmqxClient,
) -> CommandLogRead:
    slot = await repository.get_slot(session, slot_no)
    if slot is None:
        raise SlotNotFoundError(slot_no)

    cmd_id = uuid.uuid4()
    try:
        publish_status = await emqx_client.publish_command(
            device_id=device_id,
            cmd_id=str(cmd_id),
            slot_no=slot_no,
            action=body.action,
        )
    except EmqxPublishError as exc:
        await repository.record_command(
            session,
            cmd_id=cmd_id,
            device_id=device_id,
            slot_no=slot_no,
            action=body.action,
            source=body.source,
            status="failed",
        )
        raise CommandDispatchError("Failed to publish command to MQTT broker") from exc

    log = await repository.record_command(
        session,
        cmd_id=cmd_id,
        device_id=device_id,
        slot_no=slot_no,
        action=body.action,
        source=body.source,
        status=publish_status,
    )
    return CommandLogRead.model_validate(log)
