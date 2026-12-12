from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import repository
from app.db.session import get_db_session
from app.schemas.command import CommandLogRead

router = APIRouter(prefix="/api/commands", tags=["commands"])


@router.get("", response_model=list[CommandLogRead])
async def get_commands(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[CommandLogRead]:
    rows = await repository.list_commands(session, limit=limit)
    return [CommandLogRead.model_validate(row) for row in rows]
