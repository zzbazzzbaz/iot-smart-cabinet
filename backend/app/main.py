from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import commands, health, slots, webhook
from app.core.config import get_settings
from app.core.telemetry import configure_telemetry, instrument_fastapi_app


@asynccontextmanager
async def _telemetry_lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    provider = configure_telemetry(get_settings())
    try:
        yield
    finally:
        if provider is not None:
            provider.shutdown()


def create_app(*, enable_telemetry: bool = True) -> FastAPI:
    app = FastAPI(
        title="Smart Cabinet IoT API",
        version="0.1.0",
        lifespan=_telemetry_lifespan if enable_telemetry else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(slots.router)
    app.include_router(commands.router)
    app.include_router(webhook.router)

    if enable_telemetry:
        instrument_fastapi_app(app)

    return app


app = create_app()
