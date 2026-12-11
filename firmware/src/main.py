import time

import constants
from hardware import CabinetHardware
from mqtt_client import CabinetMqttClient
from network_wifi import connect_wifi


def main() -> None:
    # 1. 初始化各柜格硬件通道与网络
    hw = CabinetHardware()
    connect_wifi()

    # 收到有效控制指令后置位，驱动主循环立即回传最新状态
    need_immediate_report = False

    def handle_command(slot_no: int, action: str, cmd_id: str) -> None:
        nonlocal need_immediate_report
        if action in ("open", "close") and hw.set_lock(slot_no, action == "open"):
            print(f"[LOCK] slot={slot_no} action={action} cmd_id={cmd_id}")
            need_immediate_report = True

    # 2. 建立 MQTT 连接、订阅控制通道并上报初始状态
    mqtt = CabinetMqttClient(on_command=handle_command)
    mqtt.connect()
    mqtt.publish_telemetry(hw.read_slots())
    last_report_s = int(time.time())

    # 3. 嵌入式单线程非阻塞主循环
    # 以 50ms 节拍高频轮询下行指令，避免长 sleep 阻塞控制响应
    while True:
        mqtt.poll()
        now_s = int(time.time())
        if need_immediate_report or now_s - last_report_s >= constants.TELEMETRY_INTERVAL_S:
            mqtt.publish_telemetry(hw.read_slots())
            last_report_s = now_s
            need_immediate_report = False
        time.sleep(0.05)


if __name__ == "__main__":
    main()
