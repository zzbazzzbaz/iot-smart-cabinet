import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import insert_cabinet_slot
from app.models import CabinetSlot, CommandLog, TelemetryLog
from app.schemas import WebhookTelemetryInput


async def check_db_alive(session: AsyncSession) -> bool:
    """执行轻量探活查询确认数据库连通性。"""
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        return False
    return True


async def list_slots(session: AsyncSession) -> list[CabinetSlot]:
    """按柜格编号升序查询当前全部柜格状态。"""
    result = await session.execute(select(CabinetSlot).order_by(CabinetSlot.slot_no.asc()))
    return list(result.scalars().all())


async def get_slot(session: AsyncSession, slot_no: int) -> CabinetSlot | None:
    """按格号查询单个柜格记录。"""
    result = await session.execute(select(CabinetSlot).where(CabinetSlot.slot_no == slot_no))
    return result.scalar_one_or_none()


async def list_slot_history(session: AsyncSession, slot_no: int, limit: int) -> list[TelemetryLog]:
    """查询指定柜格最近 N 条压力历史记录，并按时间正序返回以便前端绘制折线趋势图。"""
    stmt = (
        select(TelemetryLog)
        .where(TelemetryLog.slot_no == slot_no)
        .order_by(TelemetryLog.recorded_at.desc(), TelemetryLog.id.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = list(result.scalars().all())
    return list(reversed(rows))


async def list_commands(session: AsyncSession, limit: int) -> list[CommandLog]:
    """按创建时间倒序查询最近控制指令审计记录。"""
    stmt = select(CommandLog).order_by(CommandLog.created_at.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def record_command(
    session: AsyncSession,
    *,
    cmd_id: uuid.UUID,
    device_id: str,
    slot_no: int,
    action: str,
    source: str,
    status: str,
) -> CommandLog:
    """写入一条控制指令审计日志并立即提交。"""
    log = CommandLog(
        cmd_id=cmd_id,
        device_id=device_id,
        slot_no=slot_no,
        action=action,
        source=source,
        status=status,
    )
    session.add(log)
    await session.commit()
    await session.refresh(log)
    return log


async def ingest_telemetry(session: AsyncSession, payload: WebhookTelemetryInput) -> int:
    """原子写入上行遥测数据：幂等更新当前柜格状态并追加历史时序记录。"""
    # 始终使用云端 UTC 接收时间戳入库，防止未配置 NTP 对时的嵌入式设备上报出厂纪元时间
    now = datetime.now(UTC)
    dialect_name = session.get_bind().dialect.name

    slot_rows = [
        {
            "slot_no": item.slot_no,
            "device_id": payload.device_id,
            "is_open": item.is_open,
            "pressure_raw": item.pressure_raw,
            "pressure_grams": item.pressure_grams,
            "updated_at": now,
        }
        for item in payload.slots
    ]

    insert_stmt = insert_cabinet_slot(dialect_name).values(slot_rows)
    upsert_stmt = insert_stmt.on_conflict_do_update(
        index_elements=[CabinetSlot.slot_no],
        set_={
            "device_id": insert_stmt.excluded.device_id,
            "is_open": insert_stmt.excluded.is_open,
            "pressure_raw": insert_stmt.excluded.pressure_raw,
            "pressure_grams": insert_stmt.excluded.pressure_grams,
            "updated_at": insert_stmt.excluded.updated_at,
        },
    )
    await session.execute(upsert_stmt)

    history_rows = [
        TelemetryLog(
            device_id=payload.device_id,
            slot_no=item.slot_no,
            is_open=item.is_open,
            pressure_raw=item.pressure_raw,
            pressure_grams=item.pressure_grams,
            recorded_at=now,
        )
        for item in payload.slots
    ]
    session.add_all(history_rows)
    await session.commit()
    return len(payload.slots)
