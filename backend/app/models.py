import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    SmallInteger,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy ORM 模型基类。"""


class CabinetSlot(Base):
    """柜格实时状态表：按格号保存最新门锁状态与传感器压力读数。"""

    __tablename__ = "cabinet_slots"

    slot_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pressure_raw: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pressure_grams: Mapped[float] = mapped_column(Float(precision=53), nullable=False, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class TelemetryLog(Base):
    """传感器历史遥测时序表：用于查询并绘制各柜格压力变化趋势。"""

    __tablename__ = "telemetry_logs"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    slot_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False)
    pressure_raw: Mapped[int] = mapped_column(Integer, nullable=False)
    pressure_grams: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (Index("ix_telemetry_logs_slot_recorded_at", slot_no, recorded_at.desc()),)


class CommandLog(Base):
    """下行控制指令审计日志表：记录每条开关锁指令的下发来源与投递状态。"""

    __tablename__ = "command_logs"

    cmd_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    slot_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="web")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="sent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (Index("ix_command_logs_created_at", created_at.desc()),)
