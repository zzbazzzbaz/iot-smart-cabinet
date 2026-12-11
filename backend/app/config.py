from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """服务端运行时配置（严格从环境变量或根目录 .env 读取，不设置任何敏感默认值）。"""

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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """延迟加载并缓存全局配置，便于测试环境覆写或延迟注入环境变量。"""
    return Settings()
