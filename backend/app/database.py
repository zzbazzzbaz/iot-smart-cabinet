from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import constants
from app.config import Settings, get_settings
from app.models import Base, CabinetSlot


def build_async_engine(database_url: str) -> AsyncEngine:
    """创建适用于 Serverless 环境的异步数据库引擎。

    FC 函数实例会在空闲后冻结并缩容归零，也会在并发突增时瞬间扩容。
    使用 NullPool 让每次请求用完连接即刻释放，避免长连接失效、跨事件循环报错或耗尽数据库名额。
    """
    connect_args: dict[str, object] = {}
    if database_url.startswith("postgresql+asyncpg://") and "ssl=" not in database_url:
        # 显式关闭未启用 TLS 的数据库实例连接握手，避免每次建连额外耗费一次 SSL 探测往返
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
    """按数据库方言返回支持 ON CONFLICT 语法的插入构造器（兼容 PostgreSQL 与 SQLite 单测）。"""
    return sqlite_insert(CabinetSlot) if dialect_name == "sqlite" else pg_insert(CabinetSlot)


async def ensure_schema_and_seed(engine: AsyncEngine, device_id: str) -> None:
    """幂等创建全部数据表并预置初始柜格记录（由初始化脚本或测试夹具显式调用）。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        seed_rows = [{"slot_no": slot_no, "device_id": device_id} for slot_no in constants.INITIAL_SLOT_NOS]
        stmt = insert_cabinet_slot(conn.dialect.name).values(seed_rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=[CabinetSlot.slot_no])
        await conn.execute(stmt)


async def get_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[AsyncSession]:
    """FastAPI 请求级异步数据库会话依赖。"""
    session_factory = _get_session_factory(settings.database_url)
    async with session_factory() as session:
        yield session
