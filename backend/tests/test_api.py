import json
from datetime import datetime

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main import create_app
from tests.conftest import TEST_WEBHOOK_SECRET, BrokenSession, FakeEmqxClient


async def test_health_ok(client: AsyncClient) -> None:
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "database": "connected",
        "device_id": "cabinet-01",
    }


async def test_health_returns_503_when_db_unavailable(test_settings: Settings) -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = lambda: BrokenSession()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as broken_client:
        resp = await broken_client.get("/api/health")

    assert resp.status_code == 503
    assert resp.json() == {
        "status": "error",
        "database": "disconnected",
        "device_id": "cabinet-01",
    }


async def test_list_initial_slots_seeded(client: AsyncClient) -> None:
    resp = await client.get("/api/slots")
    assert resp.status_code == 200
    slots = resp.json()
    assert [s["slot_no"] for s in slots] == [1, 2, 3]
    assert all(s["device_id"] == "cabinet-01" for s in slots)
    assert all(s["is_open"] is False for s in slots)
    assert all(s["is_occupied"] is False for s in slots)


async def test_cors_preflight_headers(client: AsyncClient) -> None:
    resp = await client.options(
        "/api/slots",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "*"


async def test_webhook_rejects_missing_or_wrong_secret(client: AsyncClient) -> None:
    payload = {
        "device_id": "cabinet-01",
        "slots": [{"slot_no": 1, "is_open": False, "pressure_raw": 100, "pressure_grams": 24.4}],
    }
    resp_missing = await client.post("/api/iot/webhook", json=payload)
    assert resp_missing.status_code == 401

    resp_wrong = await client.post(
        "/api/iot/webhook",
        json=payload,
        headers={"X-Webhook-Secret": "wrong-secret"},
    )
    assert resp_wrong.status_code == 401


async def test_webhook_ingest_updates_slots_uses_server_utc_and_returns_chronological_history(
    client: AsyncClient,
) -> None:
    first_raw = {
        "device_id": "cabinet-01",
        "ts": 946684800,
        "slots": [
            {"slot_no": 1, "is_open": False, "pressure_raw": 1240, "pressure_grams": 302.8},
            {"slot_no": 2, "is_open": False, "pressure_raw": 0, "pressure_grams": 0.0},
            {"slot_no": 3, "is_open": False, "pressure_raw": 3890, "pressure_grams": 950.0},
        ],
    }
    r1 = await client.post(
        "/api/iot/webhook",
        json=first_raw,
        headers={"X-Webhook-Secret": TEST_WEBHOOK_SECRET},
    )
    assert r1.status_code == 200
    assert r1.json() == {"status": "ok", "updated_slots": 3}

    second_emqx_envelope = {
        "topic": "cabinet/cabinet-01/telemetry",
        "clientid": "cabinet-01",
        "payload": json.dumps(
            {
                "slots": [
                    {"slot_no": 1, "is_open": True, "pressure_raw": 1600, "pressure_grams": 390.7},
                    {"slot_no": 2, "is_open": False, "pressure_raw": 10, "pressure_grams": 2.4},
                ]
            }
        ),
    }
    r2 = await client.post(
        "/api/iot/webhook",
        json=second_emqx_envelope,
        headers={"X-Webhook-Secret": TEST_WEBHOOK_SECRET},
    )
    assert r2.status_code == 200
    assert r2.json() == {"status": "ok", "updated_slots": 2}

    slots_resp = await client.get("/api/slots")
    slots = {item["slot_no"]: item for item in slots_resp.json()}
    assert slots[1]["is_open"] is True
    assert slots[1]["pressure_grams"] == 390.7
    assert slots[1]["is_occupied"] is True
    assert datetime.fromisoformat(slots[1]["updated_at"]).year >= 2026

    assert slots[2]["is_occupied"] is False
    assert slots[3]["pressure_grams"] == 950.0

    r3 = await client.post(
        "/api/iot/webhook",
        json={
            "device_id": "cabinet-01",
            "slots": [{"slot_no": 1, "is_open": True, "pressure_raw": 2000, "pressure_grams": 488.4}],
        },
        headers={"X-Webhook-Secret": TEST_WEBHOOK_SECRET},
    )
    assert r3.status_code == 200

    hist_resp = await client.get("/api/slots/1/history?limit=2")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert [point["pressure_grams"] for point in hist] == [390.7, 488.4]

    missing_hist = await client.get("/api/slots/99/history")
    assert missing_hist.status_code == 404


async def test_command_lifecycle_sent_offline_failed_and_audit_log(
    client: AsyncClient,
    fake_emqx: FakeEmqxClient,
) -> None:
    fake_emqx.next_status = "sent"
    r_sent = await client.post("/api/slots/2/command", json={"action": "open"})
    assert r_sent.status_code == 200
    body_sent = r_sent.json()
    assert body_sent["slot_no"] == 2
    assert body_sent["action"] == "open"
    assert body_sent["source"] == "web"
    assert body_sent["status"] == "sent"
    assert len(fake_emqx.calls) == 1
    assert fake_emqx.calls[0].cmd_id == body_sent["cmd_id"]

    slots_after_cmd = {s["slot_no"]: s for s in (await client.get("/api/slots")).json()}
    assert slots_after_cmd[2]["is_open"] is False

    fake_emqx.next_status = "device_offline"
    r_offline = await client.post(
        "/api/slots/2/command",
        json={"action": "close", "source": "mcp_agent"},
    )
    assert r_offline.status_code == 200
    assert r_offline.json()["status"] == "device_offline"
    assert r_offline.json()["source"] == "mcp_agent"

    fake_emqx.should_fail = True
    r_fail = await client.post("/api/slots/1/command", json={"action": "open"})
    assert r_fail.status_code == 502

    assert (await client.post("/api/slots/99/command", json={"action": "open"})).status_code == 404
    assert (await client.post("/api/slots/1/command", json={"action": "unlock"})).status_code == 422

    cmd_resp = await client.get("/api/commands?limit=10")
    assert cmd_resp.status_code == 200
    statuses = [row["status"] for row in cmd_resp.json()]
    assert len(statuses) == 3
    assert set(statuses) == {"sent", "device_offline", "failed"}
