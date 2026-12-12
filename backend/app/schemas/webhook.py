import json
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SlotTelemetryItem(BaseModel):
    slot_no: int = Field(ge=1, le=32)
    is_open: bool
    pressure_raw: int = Field(ge=0)
    pressure_grams: float = Field(ge=0.0)


class WebhookTelemetryInput(BaseModel):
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
    status: Literal["ok"]
    updated_slots: int
