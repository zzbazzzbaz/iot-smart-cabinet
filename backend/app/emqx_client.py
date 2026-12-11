import json
from typing import Annotated, Literal

import httpx
from fastapi import Depends

from app import constants
from app.config import Settings, get_settings

PublishStatus = Literal["sent", "device_offline"]


class EmqxPublishError(RuntimeError):
    """EMQX REST API 下发下行消息失败异常。"""


class EmqxClient:
    """基于 EMQX REST API v5 的无状态下行指令发布器。"""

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
        """向设备订阅的 cmd 主题发布开关指令；200 表示设备在线收到，202 表示设备当前离线。"""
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
            # EMQX v5 在目标主题无活跃订阅者时返回 202 (reason_code=16)，属正常业务离线态
            return "device_offline"
        raise EmqxPublishError(f"EMQX publish returned HTTP {response.status_code}: {response.text}")


def get_emqx_client(settings: Annotated[Settings, Depends(get_settings)]) -> EmqxClient:
    """FastAPI 依赖：构建 EMQX REST 客户端实例。"""
    return EmqxClient(
        api_url=settings.emqx_api_url,
        api_key=settings.emqx_api_key,
        api_secret=settings.emqx_api_secret,
    )
