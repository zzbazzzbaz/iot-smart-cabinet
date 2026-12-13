from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: Annotated[str, Field(min_length=1)]
    emqx_api_url: Annotated[str, Field(min_length=1)]
    emqx_api_key: Annotated[str, Field(min_length=1)]
    emqx_api_secret: Annotated[str, Field(min_length=1)]
    emqx_device_id: Annotated[str, Field(min_length=1)]
    iot_webhook_secret: Annotated[str, Field(min_length=1)]
    otel_service_name: Annotated[str, Field(min_length=1)]
    otel_exporter_otlp_traces_endpoint: Annotated[str, Field(min_length=1)]
    otel_exporter_otlp_headers: Annotated[str, Field(min_length=1)]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
