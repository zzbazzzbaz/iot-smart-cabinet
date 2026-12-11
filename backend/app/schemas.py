import json
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import constants
from app.models import CabinetSlot


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: Literal["ok", "error"]
    database: Literal["connected", "disconnected"]
    device_id: str


class SlotRead(BaseModel):
    """单个柜格的当前状态视图。"""

    slot_no: int
    device_id: str
    is_open: bool
    pressure_raw: int
    pressure_grams: float
    is_occupied: bool
    updated_at: datetime

    @classmethod
    def from_model(cls, slot: CabinetSlot) -> "SlotRead":
        return cls(
            slot_no=slot.slot_no,
            device_id=slot.device_id,
            is_open=slot.is_open,
            pressure_raw=slot.pressure_raw,
            pressure_grams=slot.pressure_grams,
            is_occupied=slot.pressure_grams >= constants.OCCUPIED_THRESHOLD_GRAMS,
            updated_at=slot.updated_at,
        )


class TelemetryPointRead(BaseModel):
    """单条传感器历史压力时序点。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slot_no: int
    is_open: bool
    pressure_raw: int
    pressure_grams: float
    recorded_at: datetime


class CommandCreateRequest(BaseModel):
    """前端或外部调用方下发的开关门控制请求。"""

    action: Literal["open", "close"]
    source: str = Field(default="web", min_length=1, max_length=32)


class CommandLogRead(BaseModel):
    """指令审计日志视图。"""

    model_config = ConfigDict(from_attributes=True)

    cmd_id: uuid.UUID
    device_id: str
    slot_no: int
    action: str
    source: str
    status: str
    created_at: datetime


class SlotTelemetryItem(BaseModel):
    """设备遥测消息中单个柜格的状态字段。"""

    slot_no: int = Field(ge=1, le=32)
    is_open: bool
    pressure_raw: int = Field(ge=0)
    pressure_grams: float = Field(ge=0.0)


class WebhookTelemetryInput(BaseModel):
    """上行遥测数据入参模型：同时兼容裸设备 JSON 与 EMQX 默认 Webhook 包装信封。"""

    device_id: str = Field(min_length=1, max_length=64)
    ts: int | None = None
    slots: list[SlotTelemetryItem] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def unwrap_emqx_envelope(cls, data: Any) -> Any:
        if not isinstance(data, dict) or "slots" in data or "payload" not in data:
            return data

        inner = data["payload"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid JSON in webhook payload") from exc

        if isinstance(inner, dict) and "device_id" not in inner and "clientid" in data:
            inner = {**inner, "device_id": data["clientid"]}
        return inner


class WebhookAckResponse(BaseModel):
    """Webhook 接收成功确认响应。"""

    status: Literal["ok"]
    updated_slots: int
