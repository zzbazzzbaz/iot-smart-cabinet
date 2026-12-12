import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

FC_FUNCTION_NAME = "iot-cabinet-api"
FC_TRIGGER_NAME = "http-default"
FC_RUNTIME = "custom-container"
FC_CONTAINER_PORT = 9000

REQUIRED_APP_ENV_KEYS = (
    "DATABASE_URL",
    "EMQX_API_URL",
    "EMQX_API_KEY",
    "EMQX_API_SECRET",
    "EMQX_DEVICE_ID",
    "IOT_WEBHOOK_SECRET",
)


def load_env_map() -> dict[str, str]:
    merged: dict[str, str] = {}
    if ROOT_ENV_PATH.exists():
        for line in ROOT_ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                merged[k.strip()] = v.strip().strip("'\"")

    for key, value in os.environ.items():
        if value:
            merged[key] = value

    missing = [
        key for key in (*REQUIRED_APP_ENV_KEYS, "ALIYUN_REGION") if not merged.get(key)
    ]
    if missing:
        raise ValueError(f"Missing required environment keys: {', '.join(missing)}")
    return merged


def run_aliyun_fc(
    env_map: dict[str, str], args: list[str], *, check: bool = True
) -> dict:
    cmd = ["aliyun"]
    profile = env_map.get("ALIYUN_CLI_PROFILE")
    if profile and not os.environ.get("GITHUB_ACTIONS"):
        cmd.extend(["-p", profile])
    cmd.extend(
        ["--region", env_map["ALIYUN_REGION"], "fc", *args, "--version", "2023-03-30"]
    )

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


def build_function_payload(env_map: dict[str, str], image: str) -> dict:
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
        "environmentVariables": {key: env_map[key] for key in REQUIRED_APP_ENV_KEYS},
    }


def delete_existing_function(env_map: dict[str, str]) -> None:
    triggers_resp = run_aliyun_fc(
        env_map,
        ["ListTriggers", "--functionName", FC_FUNCTION_NAME],
        check=False,
    )
    for trigger in triggers_resp.get("triggers", []):
        name = trigger.get("triggerName")
        if name:
            run_aliyun_fc(
                env_map,
                [
                    "DeleteTrigger",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--triggerName",
                    name,
                ],
                check=False,
            )
    run_aliyun_fc(env_map, ["DeleteFunction", "--functionName", FC_FUNCTION_NAME])


def wait_for_function_ready(env_map: dict[str, str], timeout_s: int = 180) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        fn_info = run_aliyun_fc(
            env_map, ["GetFunction", "--functionName", FC_FUNCTION_NAME]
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


def ensure_http_trigger(env_map: dict[str, str]) -> str:
    trigger_config = json.dumps(
        {
            "authType": "anonymous",
            "methods": ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "PATCH"],
        }
    )
    existing = run_aliyun_fc(
        env_map,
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
            env_map,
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


def deploy_with_rollback(env_map: dict[str, str], image: str) -> str:
    existing = run_aliyun_fc(
        env_map, ["GetFunction", "--functionName", FC_FUNCTION_NAME], check=False
    )
    exists = (
        existing.get("error_code") != "FunctionNotFound"
        and existing.get("status_code") != 404
    )
    previous_image: str | None = None

    if exists and existing.get("runtime") == FC_RUNTIME:
        previous_image = (existing.get("customContainerConfig") or {}).get("image")
    elif exists:
        delete_existing_function(env_map)
        exists = False

    payload = build_function_payload(env_map, image)

    try:
        if not exists:
            print(
                f"Creating FC 3.0 container function {FC_FUNCTION_NAME} with image {image}..."
            )
            run_aliyun_fc(
                env_map,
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
                env_map,
                [
                    "UpdateFunction",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--body",
                    json.dumps(payload),
                ],
            )

        wait_for_function_ready(env_map)
        fc_url = ensure_http_trigger(env_map)
        verify_health(fc_url)
        return fc_url
    except (RuntimeError, TimeoutError):
        if previous_image and previous_image != image:
            print(
                f"Deployment failed; rolling back {FC_FUNCTION_NAME} to {previous_image}..."
            )
            rollback_payload = build_function_payload(env_map, previous_image)
            run_aliyun_fc(
                env_map,
                [
                    "UpdateFunction",
                    "--functionName",
                    FC_FUNCTION_NAME,
                    "--body",
                    json.dumps(rollback_payload),
                ],
            )
            wait_for_function_ready(env_map)
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    args = parser.parse_args()

    env_map = load_env_map()
    fc_url = deploy_with_rollback(env_map, args.image)
    print(f"FC_PUBLIC_URL={fc_url}")


if __name__ == "__main__":
    main()
