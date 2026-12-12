import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import constants
from app.db.models import CabinetSlot
from app.db.session import insert_cabinet_slot

revision: str = "20261212_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cabinet_slots",
        sa.Column("slot_no", sa.SmallInteger(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("pressure_raw", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pressure_grams", sa.Float(precision=53), nullable=False, server_default="0.0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("slot_no"),
    )

    op.create_table(
        "telemetry_logs",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("slot_no", sa.SmallInteger(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("pressure_raw", sa.Integer(), nullable=False),
        sa.Column("pressure_grams", sa.Float(precision=53), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_telemetry_logs_slot_recorded_at",
        "telemetry_logs",
        ["slot_no", sa.text("recorded_at DESC")],
        unique=False,
    )

    op.create_table(
        "command_logs",
        sa.Column("cmd_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("slot_no", sa.SmallInteger(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="web"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="sent"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("cmd_id"),
    )
    op.create_index(
        "ix_command_logs_created_at",
        "command_logs",
        [sa.text("created_at DESC")],
        unique=False,
    )

    bind = op.get_bind()
    device_id = os.environ.get("EMQX_DEVICE_ID", "cabinet-01")
    seed_rows = [{"slot_no": slot_no, "device_id": device_id} for slot_no in constants.INITIAL_SLOT_NOS]
    stmt = insert_cabinet_slot(bind.dialect.name).values(seed_rows)
    stmt = stmt.on_conflict_do_nothing(index_elements=[CabinetSlot.slot_no])
    bind.execute(stmt)


def downgrade() -> None:
    op.drop_index("ix_command_logs_created_at", table_name="command_logs")
    op.drop_table("command_logs")
    op.drop_index("ix_telemetry_logs_slot_recorded_at", table_name="telemetry_logs")
    op.drop_table("telemetry_logs")
    op.drop_table("cabinet_slots")
