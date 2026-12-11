import json
import ssl
import time

import network
from machine import ADC, PWM, Pin
from umqtt.simple import MQTTClient

import constants


def angle_to_ns(angle: float) -> int:
    return int((544 + (2400 - 544) * angle / 180.0) * 1000)


class CabinetHardware:
    def __init__(self) -> None:
        self.slots: dict[int, dict] = {}
        for slot_no, adc_gpio, servo_gpio in constants.SLOT_PINS:
            adc = ADC(Pin(adc_gpio), atten=ADC.ATTN_11DB)

            servo = PWM(Pin(servo_gpio), freq=50)
            servo.duty_ns(angle_to_ns(0))
            self.slots[slot_no] = {"adc": adc, "servo": servo, "is_open": False}

    def set_lock(self, slot_no: int, is_open: bool) -> bool:
        slot = self.slots.get(slot_no)
        if not slot:
            return False
        slot["is_open"] = is_open
        slot["servo"].duty_ns(angle_to_ns(90 if is_open else 0))
        return True

    def read_slots(self) -> list[dict]:
        result = []
        for slot_no, _, _ in constants.SLOT_PINS:
            slot = self.slots[slot_no]
            raw = slot["adc"].read()
            result.append(
                {
                    "slot_no": slot_no,
                    "is_open": slot["is_open"],
                    "pressure_raw": raw,
                    "pressure_grams": round(raw * constants.MAX_GRAMS / constants.ADC_MAX, 1),
                }
            )
        return result


def connect_wifi() -> None:
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("[WIFI] Connecting to", constants.WIFI_SSID)
        wlan.connect(constants.WIFI_SSID, constants.WIFI_PASSWORD)
        while not wlan.isconnected():
            time.sleep(0.2)
    print("[WIFI] Connected:", wlan.ifconfig()[0])


def unix_ts() -> int:
    t = int(time.time())
    return t + constants.UNIX_EPOCH_OFFSET if t < constants.UNIX_EPOCH_OFFSET else t


def main() -> None:
    with open("/device_config.json") as f:
        cfg = json.load(f)

    device_id = cfg["emqx_device_id"]
    topic_telemetry = constants.TOPIC_TELEMETRY_TPL.format(device_id)
    topic_cmd = constants.TOPIC_CMD_TPL.format(device_id)

    hw = CabinetHardware()
    connect_wifi()

    force_publish = False

    def publish_telemetry(client: MQTTClient) -> None:
        payload = json.dumps({"device_id": device_id, "ts": unix_ts(), "slots": hw.read_slots()})
        client.publish(topic_telemetry, payload)
        print("[PUB]", topic_telemetry, payload)

    def on_cmd(topic: bytes, msg: bytes) -> None:
        nonlocal force_publish
        print("[SUB]", topic.decode(), msg.decode())
        data = json.loads(msg.decode())
        action = data.get("action")
        slot_no = int(data.get("slot_no", 0))
        if action in ("open", "close") and hw.set_lock(slot_no, action == "open"):
            print("[LOCK] slot={} action={} cmd_id={}".format(slot_no, action, data.get("cmd_id", "")))
            force_publish = True

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode = ssl.CERT_NONE
    client = MQTTClient(
        device_id,
        cfg["emqx_broker_host"],
        port=cfg["emqx_mqtt_tls_port"],
        user=cfg["emqx_mqtt_username"],
        password=cfg["emqx_mqtt_password"],
        keepalive=60,
        ssl=ctx,
    )
    client.set_callback(on_cmd)
    client.connect()
    client.subscribe(topic_cmd)
    print("[MQTT] Connected & subscribed:", topic_cmd)

    publish_telemetry(client)
    last_pub = int(time.time())

    while True:
        client.check_msg()
        now = int(time.time())
        if force_publish or now - last_pub >= constants.TELEMETRY_INTERVAL_S:
            publish_telemetry(client)
            last_pub = now
            force_publish = False
        time.sleep(0.05)


if __name__ == "__main__":
    main()
