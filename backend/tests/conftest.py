import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core import constants
from app.core.config import Settings, get_settings
from app.db.models import Base, CabinetSlot
from app.db.session import get_db_session, insert_cabinet_slot
from app.infra.emqx import EmqxClient, EmqxPublishError, PublishStatus, get_emqx_client
from app.main import create_app

TEST_WEBHOOK_SECRET = "test-webhook-secret-token"
TEST_DEVICE_ID = "cabinet-01"


@dataclass
class RecordedCommand:
    device_id: str
    cmd_id: str
    slot_no: int
    action: str


class FakeEmqxClient(EmqxClient):
    def __init__(self) -> None:
        super().__init__(
            api_url="https://emqx.example.invalid/api/v5",
            api_key="test-key",
            api_secret="test-secret",
        )
        self.next_status: PublishStatus = "sent"
        self.should_fail: bool = False
        self.calls: list[RecordedCommand] = []

    async def publish_command(
        self,
        *,
        device_id: str,
        cmd_id: str,
        slot_no: int,
        action: str,
    ) -> PublishStatus:
        self.calls.append(RecordedCommand(device_id=device_id, cmd_id=cmd_id, slot_no=slot_no, action=action))
        if self.should_fail:
            raise EmqxPublishError("Simulated EMQX error")
        return self.next_status


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite+aiosqlite:///:memory:",
        emqx_api_url="https://emqx.example.invalid/api/v5",
        emqx_api_key="test-key",
        emqx_api_secret="test-secret",
        emqx_device_id=TEST_DEVICE_ID,
        iot_webhook_secret=TEST_WEBHOOK_SECRET,
        otel_service_name="iot-cabinet-api-test",
        otel_exporter_otlp_traces_endpoint="disabled",
        otel_exporter_otlp_headers="none",
    )


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        seed_rows = [
            {"slot_no": slot_no, "device_id": TEST_DEVICE_ID} for slot_no in constants.INITIAL_SLOT_NOS
        ]
        stmt = insert_cabinet_slot(conn.dialect.name).values(seed_rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=[CabinetSlot.slot_no])
        await conn.execute(stmt)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def fake_emqx() -> FakeEmqxClient:
    return FakeEmqxClient()


@pytest.fixture
async def client(
    test_settings: Settings,
    db_engine: AsyncEngine,
    fake_emqx: FakeEmqxClient,
) -> AsyncIterator[AsyncClient]:
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app = create_app(enable_telemetry=False)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_emqx_client] = lambda: fake_emqx

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as async_client:
        yield async_client


@dataclass
class BrokenSession:
    exc: Exception = field(default_factory=lambda: TimeoutError("DB unreachable"))

    async def execute(self, *_args: object, **_kwargs: object) -> None:
        await asyncio.sleep(0)
        raise self.exc
