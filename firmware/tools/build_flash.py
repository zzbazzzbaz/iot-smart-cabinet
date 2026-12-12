import json
import urllib.request
from pathlib import Path
from typing import Annotated

from littlefs import LittleFS
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

FIRMWARE_DIR = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = FIRMWARE_DIR.parent / ".env"
SRC_DIR = FIRMWARE_DIR / "src"
BUILD_DIR = FIRMWARE_DIR / "build"

MPY_URL = "https://micropython.org/resources/firmware/ESP32_GENERIC-20241129-v1.24.1.bin"
VFS_OFFSET = "0x200000"
BLOCK_SIZE = 4096
BLOCK_COUNT = 512


class DeviceFlashSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    emqx_broker_host: Annotated[str, Field(min_length=1)]
    emqx_mqtt_tls_port: Annotated[int, Field(ge=1, le=65535)]
    emqx_device_id: Annotated[str, Field(min_length=1)]
    emqx_mqtt_username: Annotated[str, Field(min_length=1)]
    emqx_mqtt_password: Annotated[str, Field(min_length=1)]


def main() -> None:
    settings = DeviceFlashSettings()
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    mpy_bin = BUILD_DIR / "micropython.bin"
    if not mpy_bin.exists():
        urllib.request.urlretrieve(MPY_URL, mpy_bin)

    fs = LittleFS(block_size=BLOCK_SIZE, block_count=BLOCK_COUNT, disk_version=0x00020000)
    for src in sorted(SRC_DIR.glob("*.py")):
        with fs.open(f"/{src.name}", "wb") as dst:
            dst.write(src.read_bytes())
    with fs.open("/device_config.json", "wb") as dst:
        dst.write(settings.model_dump_json().encode("utf-8"))
    (BUILD_DIR / "vfs.bin").write_bytes(fs.context.buffer)

    manifest = {
        "write_flash_args": ["--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "40m"],
        "flash_settings": {"flash_mode": "dio", "flash_size": "4MB", "flash_freq": "40m"},
        "flash_files": {"0x1000": "micropython.bin", VFS_OFFSET: "vfs.bin"},
    }
    (BUILD_DIR / "flasher_args.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Built Wokwi flash image manifest: {BUILD_DIR / 'flasher_args.json'}")


if __name__ == "__main__":
    main()

# 执行逻辑说明：
# 1. 通过 pydantic-settings 从根目录 .env 严格读取 5 项 EMQX 连接配置（无默认值，缺失或空值直接报错）。
# 2. 检查并下载官方 ESP32 MicroPython 解释器固件二进制至 firmware/build/micropython.bin（已存在则复用）。
# 3. 在内存中格式化 2MB LittleFS 虚拟文件系统，将 firmware/src/ 下全部 .py 源码及 /device_config.json 写入并导出为 build/vfs.bin。
# 4. 生成 ESP-IDF / Wokwi 标准的烧录地址清单 build/flasher_args.json（0x1000 映射解释器，0x200000 映射业务文件系统）。

