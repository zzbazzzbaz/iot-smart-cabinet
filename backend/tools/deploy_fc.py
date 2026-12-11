"""打包并部署 FastAPI 后端至阿里云 FC 3.0 (cn-beijing, Python 3.12 custom.debian12)。

职责：
1. 初始化并校准 PostgreSQL 表结构与初始柜格记录；
2. 交叉编译安装 x86_64 manylinux2014 依赖并生成 FC 部署压缩包；
3. 通过临时 OSS 对象创建或更新 FC 3.0 函数及匿名 HTTP 触发器，随后清理临时压缩包。
"""

import asyncio
import json
import os
import shutil
import stat
import subprocess
import time
import zipfile
from pathlib import Path

from dotenv import dotenv_values

from app import constants
from tools.init_db import init_database

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = BACKEND_DIR.parent / ".env"
BUILD_DIR = BACKEND_DIR / "build"
STAGE_DIR = BUILD_DIR / "stage"
BUNDLE_PATH = BUILD_DIR / "fc_bundle.zip"

FC_FUNCTION_NAME = "iot-cabinet-api"
FC_TRIGGER_NAME = "http-default"
FC_RUNTIME = "custom.debian12"
FC_OFFICIAL_PYTHON312_LAYER = "acs:fc:{region}:official:layers/Python312/versions/1"

REQUIRED_DEPLOY_KEYS = (
    "ALIYUN_CLI_PROFILE",
    "ALIYUN_ACCOUNT_ID",
    "ALIYUN_REGION",
    "DATABASE_URL",
    "EMQX_API_URL",
    "EMQX_API_KEY",
    "EMQX_API_SECRET",
    "EMQX_DEVICE_ID",
    "IOT_WEBHOOK_SECRET",
)


def load_deploy_env() -> dict[str, str]:
    """严格读取部署所需的全部环境变量（无默认值，缺项或空值即报错）。"""
    if not ROOT_ENV_PATH.exists():
        raise FileNotFoundError(f"Missing root env file: {ROOT_ENV_PATH}")

    parsed = dotenv_values(ROOT_ENV_PATH)
    env_map: dict[str, str] = {}
    missing: list[str] = []
    for key in REQUIRED_DEPLOY_KEYS:
        val = parsed.get(key) or os.environ.get(key)
        if not val:
            missing.append(key)
        else:
            env_map[key] = val

    if missing:
        raise ValueError(f"Missing required deploy env keys: {', '.join(missing)}")
    return env_map


def run_cmd(
    cmd: list[str], *, cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    """执行外部 CLI 命令，继承扩展环境以确保结构化报错可用。"""
    env = {**os.environ, "ALIBABA_CLOUD_CLI_AI_MODE": "1"}
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def build_fc_bundle() -> Path:
    """使用 uv 交叉解析 Linux x86_64 Python 3.12 依赖并打成 ZIP 包。"""
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    if BUNDLE_PATH.exists():
        BUNDLE_PATH.unlink()

    packages_dir = STAGE_DIR / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)

    req_file = BUILD_DIR / "requirements.txt"
    run_cmd(
        ["uv", "export", "--no-dev", "--no-hashes", "--no-emit-project", "-o", str(req_file)],
        cwd=BACKEND_DIR,
    )
    run_cmd(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(packages_dir),
            "--python-platform",
            "x86_64-manylinux_2_28",
            "--python-version",
            "3.12",
            "--only-binary",
            ":all:",
            "-r",
            str(req_file),
        ],
        cwd=BACKEND_DIR,
    )

    shutil.copytree(
        BACKEND_DIR / "app",
        STAGE_DIR / "app",
        ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"),
    )

    with zipfile.ZipFile(BUNDLE_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(STAGE_DIR.rglob("*")):
            if file_path.is_dir():
                continue
            rel = file_path.relative_to(STAGE_DIR).as_posix()
            info = zipfile.ZipInfo(rel)
            mode = 0o755 if file_path.suffix == ".so" or "/bin/" in rel else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, file_path.read_bytes())

    size_mb = BUNDLE_PATH.stat().st_size / (1024 * 1024)
    print(f"Built FC deployment bundle: {BUNDLE_PATH} ({size_mb:.2f} MB)")
    return BUNDLE_PATH


def run_aliyun_fc(env_map: dict[str, str], args: list[str], *, check: bool = True) -> dict:
    """调用阿里云 FC 3.0 CLI (2023-03-30) 并解析 JSON 输出。"""
    cmd = [
        "aliyun",
        "-p",
        env_map["ALIYUN_CLI_PROFILE"],
        "--region",
        env_map["ALIYUN_REGION"],
        "fc",
        *args,
        "--version",
        "2023-03-30",
    ]
    proc = run_cmd(cmd, check=check)
    raw = proc.stdout.strip() or proc.stderr.strip()
    return json.loads(raw) if raw.startswith("{") else {"raw": raw, "returncode": proc.returncode}


def run_ossutil(
    env_map: dict[str, str],
    args: list[str],
    *,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """调用阿里云 ossutil 子命令（显式向内层 ossutil 透传 --region 避免误用默认地域）。"""
    cmd = [
        "aliyun",
        "-p",
        env_map["ALIYUN_CLI_PROFILE"],
        "--region",
        env_map["ALIYUN_REGION"],
        "ossutil",
        *args,
        "--region",
        env_map["ALIYUN_REGION"],
    ]
    return run_cmd(cmd, check=check)


def ensure_oss_bucket(env_map: dict[str, str], bucket: str) -> None:
    probe = run_ossutil(env_map, ["ls", f"oss://{bucket}", "--limited-num", "1"], check=False)
    if probe.returncode != 0:
        print(f"Creating OSS staging bucket oss://{bucket} ({env_map['ALIYUN_REGION']})...")
        run_ossutil(env_map, ["mb", f"oss://{bucket}", "--acl=private"])


def upload_bundle_to_oss(env_map: dict[str, str], bucket: str, object_key: str, bundle_path: Path) -> None:
    ensure_oss_bucket(env_map, bucket)
    run_ossutil(env_map, ["cp", "-f", str(bundle_path), f"oss://{bucket}/{object_key}"])


def cleanup_oss_object(env_map: dict[str, str], bucket: str, object_key: str) -> None:
    run_ossutil(env_map, ["rm", f"oss://{bucket}/{object_key}", "-f"], check=False)


def deploy_function(env_map: dict[str, str], bucket: str, object_key: str) -> None:
    region = env_map["ALIYUN_REGION"]
    payload = {
        "description": "Smart Cabinet IoT Serverless API (FastAPI + NullPool)",
        "runtime": FC_RUNTIME,
        "handler": "app.main.app",
        "cpu": 0.5,
        "memorySize": 512,
        "diskSize": 512,
        "timeout": 30,
        "instanceConcurrency": 20,
        "internetAccess": True,
        "layers": [FC_OFFICIAL_PYTHON312_LAYER.format(region=region)],
        "customRuntimeConfig": {
            "command": [
                "/opt/python3.12/bin/python3",
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                "9000",
            ],
            "port": 9000,
        },
        "environmentVariables": {
            "PATH": "/opt/python3.12/bin:/usr/local/bin:/usr/local/sbin:/usr/bin:/usr/sbin:/bin:/sbin:/opt/bin",
            "LD_LIBRARY_PATH": "/opt/python3.12/lib:/opt/lib:/usr/local/lib:/usr/lib",
            "PYTHONPATH": "/code:/code/packages:/opt/python",
            "PYTHONUNBUFFERED": "1",
            "DATABASE_URL": env_map["DATABASE_URL"],
            "EMQX_API_URL": env_map["EMQX_API_URL"],
            "EMQX_API_KEY": env_map["EMQX_API_KEY"],
            "EMQX_API_SECRET": env_map["EMQX_API_SECRET"],
            "EMQX_DEVICE_ID": env_map["EMQX_DEVICE_ID"],
            "IOT_WEBHOOK_SECRET": env_map["IOT_WEBHOOK_SECRET"],
        },
        "code": {"ossBucketName": bucket, "ossObjectName": object_key},
    }

    existing = run_aliyun_fc(env_map, ["GetFunction", "--functionName", FC_FUNCTION_NAME], check=False)
    if existing.get("error_code") == "FunctionNotFound":
        print(f"Creating FC 3.0 function {FC_FUNCTION_NAME} in {region}...")
        create_payload = {"functionName": FC_FUNCTION_NAME, **payload}
        run_aliyun_fc(env_map, ["CreateFunction", "--body", json.dumps(create_payload)])
    else:
        print(f"Updating FC 3.0 function {FC_FUNCTION_NAME} in {region}...")
        run_aliyun_fc(
            env_map,
            ["UpdateFunction", "--functionName", FC_FUNCTION_NAME, "--body", json.dumps(payload)],
        )

    for _ in range(30):
        fn_info = run_aliyun_fc(env_map, ["GetFunction", "--functionName", FC_FUNCTION_NAME])
        state = fn_info.get("state")
        update_status = fn_info.get("lastUpdateStatus")
        if state == "Failed" or update_status == "Failed":
            reason = fn_info.get("lastUpdateStatusReason") or fn_info.get("stateReason")
            raise RuntimeError(f"FC function update failed: {reason}")
        # ZIP 代码包部署时 state/lastUpdateStatus 通常直接为 None，容器镜像加速模式才会经历 Pending -> Active
        if state in ("Active", None) and update_status in ("Successful", None):
            print(f"FC function {FC_FUNCTION_NAME} is ready.")
            return
        time.sleep(2)

    raise TimeoutError(f"Timed out waiting for FC function {FC_FUNCTION_NAME} to become Active")


def ensure_http_trigger(env_map: dict[str, str]) -> str:
    trigger_config = json.dumps(
        {
            "authType": "anonymous",
            "methods": ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"],
        }
    )
    existing = run_aliyun_fc(
        env_map,
        ["GetTrigger", "--functionName", FC_FUNCTION_NAME, "--triggerName", FC_TRIGGER_NAME],
        check=False,
    )
    if existing.get("error_code") == "TriggerNotFound" or existing.get("status_code") == 404:
        print(f"Creating HTTP trigger {FC_TRIGGER_NAME}...")
        body = {
            "triggerName": FC_TRIGGER_NAME,
            "triggerType": "http",
            "qualifier": "LATEST",
            "triggerConfig": trigger_config,
        }
        trigger = run_aliyun_fc(
            env_map,
            ["CreateTrigger", "--functionName", FC_FUNCTION_NAME, "--body", json.dumps(body)],
        )
    else:
        print(f"Updating HTTP trigger {FC_TRIGGER_NAME}...")
        body = {"qualifier": "LATEST", "triggerConfig": trigger_config}
        trigger = run_aliyun_fc(
            env_map,
            [
                "UpdateTrigger",
                "--functionName",
                FC_FUNCTION_NAME,
                "--triggerName",
                FC_TRIGGER_NAME,
                "--body",
                json.dumps(body),
            ],
        )

    url_internet = trigger.get("httpTrigger", {}).get("urlInternet")
    if not url_internet:
        raise RuntimeError(f"Failed to read httpTrigger.urlInternet from trigger response: {trigger}")
    return str(url_internet).rstrip("/")


def main() -> None:
    env_map = load_deploy_env()
    asyncio.run(init_database())

    bundle_path = build_fc_bundle()
    bucket = f"iot-cabinet-fc-{env_map['ALIYUN_REGION']}-{env_map['ALIYUN_ACCOUNT_ID']}"
    object_key = f"{FC_FUNCTION_NAME}/fc_bundle.zip"

    upload_bundle_to_oss(env_map, bucket, object_key, bundle_path)
    try:
        deploy_function(env_map, bucket, object_key)
    finally:
        cleanup_oss_object(env_map, bucket, object_key)

    fc_url = ensure_http_trigger(env_map)
    print("\n=== Aliyun FC 3.0 Deployment Ready ===")
    print(f"Public URL       : {fc_url}")
    print(f"Health Endpoint  : {fc_url}/api/health")
    print(f"Webhook URL      : {fc_url}/api/iot/webhook")
    print(f"Webhook Topic    : {constants.TOPIC_TELEMETRY_FILTER}")
    print(f"Webhook Header   : {constants.WEBHOOK_SECRET_HEADER} = <IOT_WEBHOOK_SECRET from .env>")


if __name__ == "__main__":
    main()
