from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.infra.emqx import EmqxClient, get_emqx_client
from app.schemas.command import CommandCreateRequest, CommandLogRead
from app.schemas.slot import SlotRead, TelemetryPointRead
from app.services import slots as slots_service
from app.services.exceptions import CommandDispatchError, SlotNotFoundError

router = APIRouter(prefix="/api/slots", tags=["slots"])


@router.get("", response_model=list[SlotRead])
async def get_slots(session: Annotated[AsyncSession, Depends(get_db_session)]) -> list[SlotRead]:
    return await slots_service.list_slots(session)


@router.get("/{slot_no}/history", response_model=list[TelemetryPointRead])
async def get_slot_history(
    slot_no: int,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TelemetryPointRead]:
    try:
        return await slots_service.get_slot_history(session, slot_no=slot_no, limit=limit)
    except SlotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{slot_no}/command", response_model=CommandLogRead)
async def send_slot_command(
    slot_no: int,
    body: CommandCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    emqx_client: Annotated[EmqxClient, Depends(get_emqx_client)],
) -> CommandLogRead:
    try:
        return await slots_service.dispatch_slot_command(
            session,
            slot_no=slot_no,
            body=body,
            device_id=settings.emqx_device_id,
            emqx_client=emqx_client,
        )
    except SlotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CommandDispatchError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
