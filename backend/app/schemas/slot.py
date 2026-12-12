from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core import constants
from app.db.models import CabinetSlot


class SlotRead(BaseModel):
    slot_no: int
    device_id: str
    is_open: bool
    pressure_raw: int
    pressure_grams: float
    is_occupied: bool
    updated_at: datetime

    @classmethod
    def from_model(cls, slot: CabinetSlot) -> SlotRead:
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
    model_config = ConfigDict(from_attributes=True)

    id: int
    slot_no: int
    is_open: bool
    pressure_raw: int
    pressure_grams: float
    recorded_at: datetime
