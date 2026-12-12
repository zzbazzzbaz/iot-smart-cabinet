from sqlalchemy.ext.asyncio import AsyncSession

from app.infra import repository
from app.schemas.command import CommandLogRead


async def list_commands(session: AsyncSession, *, limit: int) -> list[CommandLogRead]:
    rows = await repository.list_commands(session, limit=limit)
    return [CommandLogRead.model_validate(row) for row in rows]
