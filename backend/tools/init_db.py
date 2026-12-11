"""初始化 PostgreSQL 数据表结构并写入初始柜格记录。"""

import asyncio

from app import constants
from app.config import get_settings
from app.database import build_async_engine, ensure_schema_and_seed


async def init_database() -> None:
    settings = get_settings()
    engine = build_async_engine(settings.database_url)
    try:
        await ensure_schema_and_seed(engine, settings.emqx_device_id)
    finally:
        await engine.dispose()
    slots = ", ".join(str(n) for n in constants.INITIAL_SLOT_NOS)
    print(f"Database initialized for device={settings.emqx_device_id}, seeded slots=[{slots}]")


def main() -> None:
    asyncio.run(init_database())


if __name__ == "__main__":
    main()
