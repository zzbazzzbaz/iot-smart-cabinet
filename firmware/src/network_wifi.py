import time

import network

import constants


def connect_wifi() -> str:
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("[WIFI] Connecting to", constants.WIFI_SSID)
        wlan.connect(constants.WIFI_SSID, constants.WIFI_PASSWORD)
        while not wlan.isconnected():
            time.sleep(0.2)

    ip: str = wlan.ifconfig()[0]
    print("[WIFI] Connected:", ip)
    return ip
