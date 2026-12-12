from sqlalchemy.ext.asyncio import AsyncSession

from app.infra import repository
from app.schemas.health import HealthResponse


async def check_health(session: AsyncSession, *, device_id: str) -> HealthResponse:
    alive = await repository.check_db_alive(session)
    if alive:
        return HealthResponse(status="ok", database="connected", device_id=device_id)
    return HealthResponse(status="error", database="disconnected", device_id=device_id)
