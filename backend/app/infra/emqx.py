import json
from typing import Annotated, Literal

import httpx
from fastapi import Depends

from app.core import constants
from app.core.config import Settings, get_settings

PublishStatus = Literal["sent", "device_offline"]


class EmqxPublishError(RuntimeError):
    pass


class EmqxClient:
    def __init__(
        self,
        *,
        api_url: str,
        api_key: str,
        api_secret: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_s: float = 8.0,
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._api_key = api_key
        self._api_secret = api_secret
        self._transport = transport
        self._timeout_s = timeout_s

    async def publish_command(
        self,
        *,
        device_id: str,
        cmd_id: str,
        slot_no: int,
        action: str,
    ) -> PublishStatus:
        url = f"{self._api_url}/publish"
        body = {
            "topic": constants.TOPIC_CMD_TPL.format(device_id=device_id),
            "payload": json.dumps({"cmd_id": cmd_id, "slot_no": slot_no, "action": action}),
            "qos": 1,
            "retain": False,
        }
        try:
            async with httpx.AsyncClient(
                auth=(self._api_key, self._api_secret),
                timeout=self._timeout_s,
                transport=self._transport,
            ) as client:
                response = await client.post(url, json=body)
        except httpx.HTTPError as exc:
            raise EmqxPublishError(f"Failed to reach EMQX API: {exc}") from exc

        if response.status_code == 200:
            return "sent"
        if response.status_code == 202:
            return "device_offline"
        raise EmqxPublishError(f"EMQX publish returned HTTP {response.status_code}: {response.text}")


def get_emqx_client(settings: Annotated[Settings, Depends(get_settings)]) -> EmqxClient:
    return EmqxClient(
        api_url=settings.emqx_api_url,
        api_key=settings.emqx_api_key,
        api_secret=settings.emqx_api_secret,
    )
