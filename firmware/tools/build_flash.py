"""宿主机固件打包脚本（仅在 Mac Python 3.14 运行，不进入 ESP32 芯片）。

职责：
1. 严格校验根目录 .env 中的 EMQX 连接配置（无默认值，缺项即报错）；
2. 下载官方 ESP32 MicroPython 解释器固件（烧录地址 0x1000）；
3. 将 src/ 下全部 .py 源码与 /device_config.json 打包为 2MB LittleFS 镜像 vfs.bin（烧录地址 0x200000）；
4. 生成 Wokwi / ESP-IDF 标准的烧录地址清单 flasher_args.json。
"""

import json
import urllib.request
from pathlib import Path

from littlefs import LittleFS

FIRMWARE_DIR = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = FIRMWARE_DIR.parent / ".env"
SRC_DIR = FIRMWARE_DIR / "src"
BUILD_DIR = FIRMWARE_DIR / "build"

MPY_URL = "https://micropython.org/resources/firmware/ESP32_GENERIC-20241129-v1.24.1.bin"
VFS_OFFSET = "0x200000"
BLOCK_SIZE = 4096
BLOCK_COUNT = 512

REQUIRED_ENV_KEYS = (
    "EMQX_BROKER_HOST",
    "EMQX_MQTT_TLS_PORT",
    "EMQX_DEVICE_ID",
    "EMQX_MQTT_USERNAME",
    "EMQX_MQTT_PASSWORD",
)


def load_device_config() -> dict[str, str | int]:
    if not ROOT_ENV_PATH.exists():
        raise FileNotFoundError(f"Missing env file: {ROOT_ENV_PATH}")

    raw: dict[str, str] = {}
    for line in ROOT_ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            raw[k.strip()] = v.strip().strip("'\"")

    missing = [k for k in REQUIRED_ENV_KEYS if not raw.get(k)]
    if missing:
        raise ValueError(f"Missing required env keys in {ROOT_ENV_PATH}: {', '.join(missing)}")

    return {
        "emqx_broker_host": raw["EMQX_BROKER_HOST"],
        "emqx_mqtt_tls_port": int(raw["EMQX_MQTT_TLS_PORT"]),
        "emqx_device_id": raw["EMQX_DEVICE_ID"],
        "emqx_mqtt_username": raw["EMQX_MQTT_USERNAME"],
        "emqx_mqtt_password": raw["EMQX_MQTT_PASSWORD"],
    }


def main() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 下载或复用官方 MicroPython 解释器二进制
    mpy_bin = BUILD_DIR / "micropython.bin"
    if not mpy_bin.exists():
        urllib.request.urlretrieve(MPY_URL, mpy_bin)

    # 2. 在内存中格式化 2MB LittleFS 虚拟磁盘，写入全部芯片端源码和 /device_config.json
    fs = LittleFS(block_size=BLOCK_SIZE, block_count=BLOCK_COUNT, disk_version=0x00020000)
    for src in sorted(SRC_DIR.glob("*.py")):
        with fs.open(f"/{src.name}", "wb") as dst:
            dst.write(src.read_bytes())
    with fs.open("/device_config.json", "wb") as dst:
        dst.write(json.dumps(load_device_config()).encode("utf-8"))
    (BUILD_DIR / "vfs.bin").write_bytes(fs.context.buffer)

    # 3. 写出烧录地址映射表，供 wokwi.toml（或真板 esptool）按地址加载两块二进制
    manifest = {
        "write_flash_args": ["--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "40m"],
        "flash_settings": {"flash_mode": "dio", "flash_size": "4MB", "flash_freq": "40m"},
        "flash_files": {"0x1000": "micropython.bin", VFS_OFFSET: "vfs.bin"},
    }
    (BUILD_DIR / "flasher_args.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Built Wokwi flash image manifest: {BUILD_DIR / 'flasher_args.json'}")


if __name__ == "__main__":
    main()
