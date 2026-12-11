from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import commands, health, slots, webhook


def create_app() -> FastAPI:
    """构建配置完整的无状态 FastAPI 应用实例。"""
    app = FastAPI(title="Smart Cabinet IoT API", version="0.1.0")

    # 开放跨域访问供本地或独立部署的 Vue 前端调用；未启用 Cookie 鉴权故保持 allow_credentials=False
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
