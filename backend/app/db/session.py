from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import constants
from app.core.config import Settings, get_settings
from app.db.models import Base, CabinetSlot


def build_async_engine(database_url: str) -> AsyncEngine:
    connect_args: dict[str, object] = {}
    if database_url.startswith("postgresql+asyncpg://") and "ssl=" not in database_url:
        connect_args = {"ssl": False, "timeout": 10}

    return create_async_engine(
        database_url,
        poolclass=NullPool,
        connect_args=connect_args,
    )


@lru_cache(maxsize=4)
def _get_session_factory(database_url: str) -> async_sessionmaker[AsyncSession]:
    engine = build_async_engine(database_url)
    return async_sessionmaker(engine, expire_on_commit=False)


def insert_cabinet_slot(dialect_name: str):
    return sqlite_insert(CabinetSlot) if dialect_name == "sqlite" else pg_insert(CabinetSlot)


async def ensure_schema_and_seed(engine: AsyncEngine, device_id: str) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        seed_rows = [{"slot_no": slot_no, "device_id": device_id} for slot_no in constants.INITIAL_SLOT_NOS]
        stmt = insert_cabinet_slot(conn.dialect.name).values(seed_rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=[CabinetSlot.slot_no])
        await conn.execute(stmt)


async def get_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[AsyncSession]:
    session_factory = _get_session_factory(settings.database_url)
    async with session_factory() as session:
        yield session
