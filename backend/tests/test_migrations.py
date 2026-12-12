import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_alembic_upgrade_seeds_slots_and_downgrade_cleans_tables(tmp_path: Path) -> None:
    db_file = tmp_path / "migration_test.db"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(cfg, "head")

    with sqlite3.connect(db_file) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"cabinet_slots", "telemetry_logs", "command_logs", "alembic_version"}.issubset(tables)
        slots = [row[0] for row in conn.execute("SELECT slot_no FROM cabinet_slots ORDER BY slot_no")]
        assert slots == [1, 2, 3]

    command.downgrade(cfg, "base")

    with sqlite3.connect(db_file) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "cabinet_slots" not in tables
        assert "telemetry_logs" not in tables
        assert "command_logs" not in tables
