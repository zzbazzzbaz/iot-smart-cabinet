import json
import ssl
import time
import network
from machine import ADC, PWM, Pin
from umqtt.simple import MQTTClient

import constants


def load_device_config():
    with open("/device_config.json", "r") as f:
        return json.load(f)


def angle_to_ns(angle):
    pulse_us = 544 + (2400 - 544) * angle / 180.0
    return int(pulse_us * 1000)


class CabinetHardware:
    def __init__(self):
        self.slots = {}
        for slot_no, adc_gpio, servo_gpio in constants.SLOT_PINS:
            adc = ADC(Pin(adc_gpio))
            adc.atten(ADC.ATTN_11DB)
            adc.width(ADC.WIDTH_12BIT)

            servo = PWM(Pin(servo_gpio), freq=50)
            servo.duty_ns(angle_to_ns(0))

            self.slots[slot_no] = {
                "adc": adc,
                "servo": servo,
                "is_open": False,
                "last_raw": 0,
            }

    def set_lock(self, slot_no, is_open):
        slot = self.slots.get(slot_no)
        if not slot:
            return False
        slot["is_open"] = is_open
        slot["servo"].duty_ns(angle_to_ns(90 if is_open else 0))
        return True

    def read_slots(self):
        result = []
        changed = False
        for slot_no, _, _ in constants.SLOT_PINS:
            slot = self.slots[slot_no]
            raw = slot["adc"].read()
            if abs(raw - slot["last_raw"]) >= constants.CHANGE_THRESHOLD_RAW:
                changed = True
                slot["last_raw"] = raw
            grams = round(raw * constants.MAX_GRAMS / constants.ADC_MAX, 1)
            result.append(
                {
                    "slot_no": slot_no,
                    "is_open": slot["is_open"],
                    "pressure_raw": raw,
                    "pressure_grams": grams,
                }
            )
        return result, changed


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("[WIFI] Connecting to", constants.WIFI_SSID)
        wlan.connect(constants.WIFI_SSID, constants.WIFI_PASSWORD)
        while not wlan.isconnected():
            time.sleep_ms(200)
    print("[WIFI] Connected:", wlan.ifconfig()[0])
    try:
        import ntptime

        ntptime.timeout = 2
        ntptime.settime()
        print("[NTP] Time synced")
    except Exception as exc:
        print("[NTP] Skipped:", exc)


def unix_ts():
    t = time.time()
    return t + constants.UNIX_EPOCH_OFFSET if t < constants.UNIX_EPOCH_OFFSET else t


def create_mqtt_client(cfg, on_message):
    broker = cfg["emqx_broker_host"]
    kwargs = {
        "port": cfg["emqx_mqtt_tls_port"],
        "user": cfg["emqx_mqtt_username"],
        "password": cfg["emqx_mqtt_password"],
        "keepalive": 60,
    }
    if hasattr(ssl, "SSLContext"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.verify_mode = ssl.CERT_NONE
        kwargs["ssl"] = ctx
    else:
        kwargs["ssl"] = True
        kwargs["ssl_params"] = {"server_hostname": broker}

    client = MQTTClient(cfg["emqx_device_id"], broker, **kwargs)
    client.set_callback(on_message)
    return client


def main():
    cfg = load_device_config()
    device_id = cfg["emqx_device_id"]
    topic_telemetry = constants.TOPIC_TELEMETRY_TPL.format(device_id)
    topic_cmd = constants.TOPIC_CMD_TPL.format(device_id)

    hw = CabinetHardware()
    connect_wifi()

    force_publish = False

    def publish_telemetry(client, slots_data=None):
        if slots_data is None:
            slots_data, _ = hw.read_slots()
        payload = json.dumps(
            {
                "device_id": device_id,
                "ts": unix_ts(),
                "slots": slots_data,
            }
        )
        client.publish(topic_telemetry, payload)
        print("[PUB]", topic_telemetry, payload)

    def on_cmd(topic, msg):
        nonlocal force_publish
        print("[SUB]", topic.decode(), msg.decode())
        try:
            data = json.loads(msg.decode())
            slot_no = int(data.get("slot_no", 0))
            action = data.get("action", "")
            if action not in ("open", "close"):
                print("[WARN] Invalid action:", action)
                return
            if hw.set_lock(slot_no, action == "open"):
                print("[LOCK] slot={} action={} cmd_id={}".format(slot_no, action, data.get("cmd_id", "")))
                force_publish = True
            else:
                print("[WARN] Unknown slot_no:", slot_no)
        except Exception as exc:
            print("[ERR] Bad command payload:", exc)

    def connect_mqtt():
        client = create_mqtt_client(cfg, on_cmd)
        print("[MQTT] Connecting to {}:{}".format(cfg["emqx_broker_host"], cfg["emqx_mqtt_tls_port"]))
        client.connect()
        client.subscribe(topic_cmd)
        print("[MQTT] Connected & subscribed:", topic_cmd)
        return client

    client = connect_mqtt()
    publish_telemetry(client)
    last_pub_ms = time.ticks_ms()

    while True:
        try:
            client.check_msg()
            now_ms = time.ticks_ms()
            slots_data, sensor_changed = hw.read_slots()
            elapsed_ms = time.ticks_diff(now_ms, last_pub_ms)

            if (
                force_publish
                or elapsed_ms >= constants.TELEMETRY_INTERVAL_MS
                or (sensor_changed and elapsed_ms >= 250)
            ):
                publish_telemetry(client, slots_data)
                last_pub_ms = now_ms
                force_publish = False

            time.sleep_ms(50)
        except OSError as exc:
            print("[MQTT] Connection lost, reconnecting:", exc)
            time.sleep_ms(1000)
            try:
                client = connect_mqtt()
                force_publish = True
            except Exception as retry_exc:
                print("[MQTT] Reconnect failed:", retry_exc)


if __name__ == "__main__":
    main()
