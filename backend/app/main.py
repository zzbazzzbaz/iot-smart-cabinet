from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import commands, health, slots, webhook


def create_app() -> FastAPI:
    app = FastAPI(title="Smart Cabinet IoT API", version="0.1.0")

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
    return app


app = create_app()
