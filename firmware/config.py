from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class FirmwareSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    emqx_broker_host: str
    emqx_mqtt_tls_port: int
    emqx_device_id: str
    emqx_mqtt_username: str
    emqx_mqtt_password: str


settings = FirmwareSettings()
