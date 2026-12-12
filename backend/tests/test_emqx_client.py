import base64
import json
from collections.abc import Callable

import httpx
import pytest

from app.clients.emqx import EmqxClient, EmqxPublishError


def _make_client(handler: Callable[[httpx.Request], httpx.Response]) -> EmqxClient:
    return EmqxClient(
        api_url="https://broker.example.com:8443/api/v5/",
        api_key="app-key",
        api_secret="app-secret",
        transport=httpx.MockTransport(handler),
    )


async def test_emqx_publish_returns_sent_and_formats_request() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"id": "msg-1"})

    client = _make_client(handler)
    status = await client.publish_command(
        device_id="cabinet-01",
        cmd_id="cmd-123",
        slot_no=2,
        action="open",
    )

    assert status == "sent"
    assert captured["method"] == "POST"
    assert captured["url"] == "https://broker.example.com:8443/api/v5/publish"
    expected_token = base64.b64encode(b"app-key:app-secret").decode("ascii")
    assert captured["auth"] == f"Basic {expected_token}"

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["topic"] == "cabinet/cabinet-01/cmd"
    assert body["qos"] == 1
    assert body["retain"] is False
    assert json.loads(body["payload"]) == {"cmd_id": "cmd-123", "slot_no": 2, "action": "open"}


async def test_emqx_publish_202_means_device_offline() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(202, json={"reason_code": 16, "message": "no_matching_subscribers"})

    client = _make_client(handler)
    status = await client.publish_command(
        device_id="cabinet-01",
        cmd_id="cmd-456",
        slot_no=1,
        action="close",
    )
    assert status == "device_offline"


async def test_emqx_publish_500_raises_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal broker error")

    client = _make_client(handler)
    with pytest.raises(EmqxPublishError, match="HTTP 500"):
        await client.publish_command(
            device_id="cabinet-01",
            cmd_id="cmd-789",
            slot_no=3,
            action="open",
        )


async def test_emqx_publish_network_failure_raises_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client = _make_client(handler)
    with pytest.raises(EmqxPublishError, match="Failed to reach EMQX API"):
        await client.publish_command(
            device_id="cabinet-01",
            cmd_id="cmd-999",
            slot_no=1,
            action="open",
        )
