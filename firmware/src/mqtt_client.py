import json
import ssl
import time

from umqtt.simple import MQTTClient

import constants


def load_device_config() -> dict:
    with open("/device_config.json") as f:
        return json.load(f)


def unix_ts() -> int:
    t = int(time.time())
    return t + constants.UNIX_EPOCH_OFFSET if t < constants.UNIX_EPOCH_OFFSET else t


class CabinetMqttClient:

    def __init__(self, on_command) -> None:
        cfg = load_device_config()
        self.device_id: str = cfg["emqx_device_id"]
        self.topic_telemetry = constants.TOPIC_TELEMETRY_TPL.format(self.device_id)
        self.topic_cmd = constants.TOPIC_CMD_TPL.format(self.device_id)
        self._on_command = on_command

        # 启用 TLS 客户端加密传输（跳过根证书链校验以降低嵌入式内存占用）
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.verify_mode = ssl.CERT_NONE

        self._client = MQTTClient(
            self.device_id,
            cfg["emqx_broker_host"],
            port=cfg["emqx_mqtt_tls_port"],
            user=cfg["emqx_mqtt_username"],
            password=cfg["emqx_mqtt_password"],
            keepalive=60,
            ssl=ctx,
        )
        self._client.set_callback(self._handle_raw_message)

    def _handle_raw_message(self, topic: bytes, msg: bytes) -> None:
        """底层 MQTT 订阅回调：解码 JSON 载荷并分发给上层指令处理器。"""
        print("[SUB]", topic.decode(), msg.decode())
        data = json.loads(msg.decode())
        slot_no = int(data.get("slot_no", 0))
        action = str(data.get("action", ""))
        cmd_id = str(data.get("cmd_id", ""))
        self._on_command(slot_no, action, cmd_id)

    def connect(self) -> None:
        self._client.connect()
        self._client.subscribe(self.topic_cmd)
        print("[MQTT] Connected & subscribed:", self.topic_cmd)

    def poll(self) -> None:
        """非阻塞检查网卡缓冲区，有下行消息时触发回调。"""
        self._client.check_msg()

    def publish_telemetry(self, slots: list[dict]) -> None:
        payload = json.dumps(
            {
                "device_id": self.device_id,
                "ts": unix_ts(),
                "slots": slots,
            }
        )
        self._client.publish(self.topic_telemetry, payload)
        print("[PUB]", self.topic_telemetry, payload)
