import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings

FC_FUNCTION_NAME = "iot-cabinet-api"
FC_TRIGGER_NAME = "http-default"
FC_RUNTIME = "custom-container"
FC_CONTAINER_PORT = 9000
FC_SLS_PROJECT = "iot-cabinet-logs-bj"
FC_SLS_LOGSTORE = "iot-cabinet-api"


def load_backend_env() -> dict[str, str]:
    settings = get_settings()
    return {key.upper(): str(value) for key, value in settings.model_dump().items()}


def run_aliyun_fc(region: str, args: list[str], *, check: bool = True) -> dict:
    cmd = ["aliyun"]
    profile = os.environ.get("ALIYUN_CLI_PROFILE")
    if profile and not os.environ.get("GITHUB_ACTIONS"):
        cmd.extend(["-p", profile])
    cmd.extend(["--region", region, "fc", *args, "--version", "2023-03-30"])

    proc = subprocess.run(
        cmd,
        env={**os.environ, "ALIBABA_CLOUD_CLI_AI_MODE": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    raw = proc.stdout.strip() or proc.stderr.strip()
    return (
        json.loads(raw)
        if raw.startswith("{")
        else {"raw": raw, "returncode": proc.returncode}
    )


def build_function_payload(app_env: dict[str, str], image: str) -> dict:
    return {
        "description": "Smart Cabinet IoT Serverless API (Python 3.14 Custom Container)",
        "runtime": FC_RUNTIME,
        "cpu": 0.5,
        "memorySize": 512,
        "diskSize": 512,
        "timeout": 30,
        "instanceConcurrency": 20,
        "internetAccess": True,
        "customContainerConfig": {
            "image": image,
            "port": FC_CONTAINER_PORT,
        },
        "logConfig": {
            "project": FC_SLS_PROJECT,
            "logstore": FC_SLS_LOGSTORE,
            "enableRequestMetrics": True,
            "enableInstanceMetrics": True,
            "logBeginRule": "DefaultRegex",
        },
        "environmentVariables": app_env,
    }


def delete_existing_function(region: str) -> None:
    triggers_resp = run_aliyun_fc(
        region,
        ["ListTriggers", "--functionName", FC_FUNCTION_NAME],
        check=False,
    )
    for trigger in triggers_resp.get("triggers", []):
        name = trigger.get("triggerName")
        if name:
            run_aliyun_fc(
                region,
                [
                    "DeleteTrigger",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--triggerName",
                    name,
                ],
                check=False,
            )
    run_aliyun_fc(region, ["DeleteFunction", "--functionName", FC_FUNCTION_NAME])


def wait_for_function_ready(region: str, timeout_s: int = 180) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        fn_info = run_aliyun_fc(
            region, ["GetFunction", "--functionName", FC_FUNCTION_NAME]
        )
        state = fn_info.get("state")
        update_status = fn_info.get("lastUpdateStatus")
        if state == "Failed" or update_status == "Failed":
            reason = fn_info.get("lastUpdateStatusReason") or fn_info.get("stateReason")
            raise RuntimeError(f"FC function failed: {reason}")
        if state in ("Active", None) and update_status in ("Successful", None):
            print(f"FC function {FC_FUNCTION_NAME} is Active.")
            return
        time.sleep(3)
    raise TimeoutError(
        f"Timed out waiting for FC function {FC_FUNCTION_NAME} to become Active"
    )


def ensure_http_trigger(region: str) -> str:
    trigger_config = json.dumps(
        {
            "authType": "anonymous",
            "methods": ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"],
        }
    )
    existing = run_aliyun_fc(
        region,
        [
            "GetTrigger",
            "--functionName",
            FC_FUNCTION_NAME,
            "--triggerName",
            FC_TRIGGER_NAME,
        ],
        check=False,
    )
    if (
        existing.get("error_code") == "TriggerNotFound"
        or existing.get("status_code") == 404
    ):
        body = {
            "triggerName": FC_TRIGGER_NAME,
            "triggerType": "http",
            "qualifier": "LATEST",
            "triggerConfig": trigger_config,
        }
        trigger = run_aliyun_fc(
            region,
            [
                "CreateTrigger",
                "--functionName",
                FC_FUNCTION_NAME,
                "--body",
                json.dumps(body),
            ],
        )
    else:
        body = {"qualifier": "LATEST", "triggerConfig": trigger_config}
        trigger = run_aliyun_fc(
            region,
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
        raise RuntimeError(f"Failed to read httpTrigger.urlInternet: {trigger}")
    return str(url_internet).rstrip("/")


def verify_health(fc_url: str, retries: int = 10) -> None:
    health_url = f"{fc_url}/api/health"
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            with urllib.request.urlopen(health_url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if resp.status == 200 and data.get("status") == "ok":
                    print(f"Health check passed: {data}")
                    return
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
        ) as exc:
            last_err = exc
        time.sleep(3)
    raise RuntimeError(f"Health check failed for {health_url}: {last_err}")


def deploy_with_rollback(region: str, app_env: dict[str, str], image: str) -> str:
    existing = run_aliyun_fc(
        region, ["GetFunction", "--functionName", FC_FUNCTION_NAME], check=False
    )
    exists = (
        existing.get("error_code") != "FunctionNotFound"
        and existing.get("status_code") != 404
    )
    previous_image: str | None = None

    if exists and existing.get("runtime") == FC_RUNTIME:
        previous_image = (existing.get("customContainerConfig") or {}).get("image")
    elif exists:
        delete_existing_function(region)
        exists = False

    payload = build_function_payload(app_env, image)

    try:
        if not exists:
            print(
                f"Creating FC 3.0 container function {FC_FUNCTION_NAME} with image {image}..."
            )
            run_aliyun_fc(
                region,
                [
                    "CreateFunction",
                    "--body",
                    json.dumps({"functionName": FC_FUNCTION_NAME, **payload}),
                ],
            )
        else:
            print(
                f"Updating FC 3.0 container function {FC_FUNCTION_NAME} with image {image}..."
            )
            run_aliyun_fc(
                region,
                [
                    "UpdateFunction",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--body",
                    json.dumps(payload),
                ],
            )

        wait_for_function_ready(region)
        fc_url = ensure_http_trigger(region)
        verify_health(fc_url)
        return fc_url
    except (RuntimeError, TimeoutError):
        if previous_image and previous_image != image:
            print(
                f"Deployment failed; rolling back {FC_FUNCTION_NAME} to {previous_image}..."
            )
            rollback_payload = build_function_payload(app_env, previous_image)
            run_aliyun_fc(
                region,
                [
                    "UpdateFunction",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--body",
                    json.dumps(rollback_payload),
                ],
            )
            wait_for_function_ready(region)
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--region", default="cn-beijing")
    args = parser.parse_args()

    app_env = load_backend_env()
    fc_url = deploy_with_rollback(args.region, app_env, args.image)
    print(f"FC_PUBLIC_URL={fc_url}")


if __name__ == "__main__":
    main()

# 执行逻辑说明：
# 1. 解析命令行传入的容器镜像地址（--image）与地域（--region），直接复用 backend/app/core/config.py 的 Settings 从 .env 读取并校验后端所需环境变量（不重复维护 Key 清单，也不透传固件等无关密钥）。
# 2. 查询阿里云 FC 3.0 上目标函数 iot-cabinet-api 是否存在，记录其当前运行的旧镜像地址用于异常回滚。
# 3. 若函数不存在则创建 custom-container 函数；若旧函数不是容器运行时则先清理重建；否则直接更新镜像、环境变量与 SLS 日志配置（iot-cabinet-logs-bj / iot-cabinet-api）。
# 4. 轮询 GetFunction 等待函数状态就绪（Active / Successful），随后创建或更新匿名 HTTP 触发器（http-default）。
# 5. 多次重试调用公网 GET /api/health 进行健康检查，确认容器与数据库连接正常后输出公网 URL。
# 6. 若步骤 3~5 任一环节失败且存在旧版容器镜像，自动将 FC 函数回滚至旧镜像并等待恢复，再向上抛出异常终止发布。
