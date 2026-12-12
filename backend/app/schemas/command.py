import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CommandCreateRequest(BaseModel):
    action: Literal["open", "close"]
    source: str = Field(default="web", min_length=1, max_length=32)


class CommandLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cmd_id: uuid.UUID
    device_id: str
    slot_no: int
    action: str
    source: str
    status: str
    created_at: datetime
