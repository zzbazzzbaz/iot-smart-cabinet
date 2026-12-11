"""Build ESP32 MicroPython LittleFS image and flasher_args.json for Wokwi."""

import json
import urllib.request
from pathlib import Path
from littlefs import LittleFS

from config import settings

FIRMWARE_DIR = Path(__file__).resolve().parent
BUILD_DIR = FIRMWARE_DIR / "build"
MPY_URL = "https://micropython.org/resources/firmware/ESP32_GENERIC-20241129-v1.24.1.bin"

# Partition `vfs` in ESP32_GENERIC v1.24.1: offset 0x200000, size 0x200000 (512 * 4096)
VFS_OFFSET = "0x200000"
BLOCK_SIZE = 4096
BLOCK_COUNT = 512


def ensure_micropython_bin() -> Path:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    mpy_bin = BUILD_DIR / "micropython.bin"
    if not mpy_bin.exists():
        print(f"Downloading {MPY_URL} ...")
        urllib.request.urlretrieve(MPY_URL, mpy_bin)
    return mpy_bin


def build_vfs(files: list[Path], runtime_cfg: dict) -> Path:
    fs = LittleFS(block_size=BLOCK_SIZE, block_count=BLOCK_COUNT, disk_version=0x00020000)
    for src in files:
        with fs.open(f"/{src.name}", "wb") as dst:
            dst.write(src.read_bytes())
    with fs.open("/device_config.json", "wb") as dst:
        dst.write(json.dumps(runtime_cfg).encode("utf-8"))
    vfs_bin = BUILD_DIR / "vfs.bin"
    vfs_bin.write_bytes(fs.context.buffer)
    return vfs_bin


def write_flasher_args() -> Path:
    args_path = BUILD_DIR / "flasher_args.json"
    args_path.write_text(
        json.dumps(
            {
                "write_flash_args": ["--flash_mode", "dio", "--flash_size", "4MB", "--flash_freq", "40m"],
                "flash_settings": {"flash_mode": "dio", "flash_size": "4MB", "flash_freq": "40m"},
                "flash_files": {
                    "0x1000": "micropython.bin",
                    VFS_OFFSET: "vfs.bin",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return args_path


def main() -> None:
    ensure_micropython_bin()
    build_vfs(
        [FIRMWARE_DIR / "constants.py", FIRMWARE_DIR / "main.py"],
        settings.model_dump(),
    )
    args_path = write_flasher_args()
    print(f"Built Wokwi flash image manifest: {args_path}")


if __name__ == "__main__":
    main()
