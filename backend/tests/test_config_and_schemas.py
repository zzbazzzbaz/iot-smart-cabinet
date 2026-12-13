import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.db.models import CabinetSlot
from app.schemas.slot import SlotRead
from app.schemas.webhook import WebhookTelemetryInput

ENV_KEYS = (
    "DATABASE_URL",
    "EMQX_API_URL",
    "EMQX_API_KEY",
    "EMQX_API_SECRET",
    "EMQX_DEVICE_ID",
    "IOT_WEBHOOK_SECRET",
    "OTEL_SERVICE_NAME",
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_EXPORTER_OTLP_HEADERS",
)


def test_settings_require_all_env_vars_without_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_reject_empty_string_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.setenv(key, "")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_webhook_schema_accepts_raw_device_payload() -> None:
    model = WebhookTelemetryInput.model_validate(
        {
            "device_id": "cabinet-01",
            "ts": 946684800,
            "slots": [
                {"slot_no": 1, "is_open": False, "pressure_raw": 1240, "pressure_grams": 302.8},
            ],
        }
    )
    assert model.device_id == "cabinet-01"
    assert model.ts == 946684800
    assert len(model.slots) == 1
    assert model.slots[0].pressure_grams == 302.8


def test_webhook_schema_unwraps_emqx_string_payload_and_clientid_fallback() -> None:
    raw_payload = json.dumps(
        {
            "ts": 1765450000,
            "slots": [
                {"slot_no": 1, "is_open": True, "pressure_raw": 0, "pressure_grams": 0.0},
                {"slot_no": 2, "is_open": False, "pressure_raw": 2048, "pressure_grams": 500.1},
            ],
        }
    )
    model = WebhookTelemetryInput.model_validate(
        {
            "topic": "cabinet/cabinet-01/telemetry",
            "clientid": "cabinet-01",
            "qos": 0,
            "timestamp": 1765450000123,
            "payload": raw_payload,
        }
    )
    assert model.device_id == "cabinet-01"
    assert len(model.slots) == 2
    assert model.slots[1].pressure_raw == 2048


def test_webhook_schema_unwraps_emqx_dict_payload() -> None:
    model = WebhookTelemetryInput.model_validate(
        {
            "topic": "cabinet/cabinet-01/telemetry",
            "clientid": "cabinet-01",
            "payload": {
                "device_id": "cabinet-01",
                "slots": [
                    {"slot_no": 3, "is_open": False, "pressure_raw": 3890, "pressure_grams": 950.0},
                ],
            },
        }
    )
    assert model.device_id == "cabinet-01"
    assert model.slots[0].slot_no == 3


def test_webhook_schema_rejects_malformed_json_and_empty_slots() -> None:
    with pytest.raises(ValidationError):
        WebhookTelemetryInput.model_validate({"clientid": "cabinet-01", "payload": "{invalid json"})

    with pytest.raises(ValidationError):
        WebhookTelemetryInput.model_validate({"device_id": "cabinet-01", "slots": []})


def test_slot_read_occupancy_threshold() -> None:
    now = datetime.now(UTC)
    empty_slot = CabinetSlot(
        slot_no=1,
        device_id="cabinet-01",
        is_open=False,
        pressure_raw=80,
        pressure_grams=19.9,
        updated_at=now,
    )
    occupied_slot = CabinetSlot(
        slot_no=2,
        device_id="cabinet-01",
        is_open=True,
        pressure_raw=82,
        pressure_grams=20.0,
        updated_at=now,
    )
    assert SlotRead.from_model(empty_slot).is_occupied is False
    assert SlotRead.from_model(occupied_slot).is_occupied is True
