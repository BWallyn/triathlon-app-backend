"""Add sleep and daily_metrics tables, sync_logs daily counters.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

_INT = sa.Integer()


def upgrade() -> None:
    op.create_table(
        "sleep",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("garmin_sleep_id", sa.BigInteger(), nullable=True),
        sa.Column("start_time", sa.DateTime(), nullable=True),
        sa.Column("end_time", sa.DateTime(), nullable=True),
        sa.Column("total_s", _INT, nullable=False),
        sa.Column("deep_s", _INT, nullable=True),
        sa.Column("light_s", _INT, nullable=True),
        sa.Column("rem_s", _INT, nullable=True),
        sa.Column("awake_s", _INT, nullable=True),
        sa.Column("nap_s", _INT, nullable=True),
        sa.Column("score", _INT, nullable=True),
        sa.Column("awake_count", _INT, nullable=True),
        sa.Column("avg_hr", sa.Float(), nullable=True),
        sa.Column("avg_spo2", sa.Float(), nullable=True),
        sa.Column("avg_respiration", sa.Float(), nullable=True),
        sa.Column("avg_stress", sa.Float(), nullable=True),
        sa.Column("scores", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "daily_metrics",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("resting_hr", _INT, nullable=True),
        sa.Column("min_hr", _INT, nullable=True),
        sa.Column("max_hr", _INT, nullable=True),
        sa.Column("hrv_last_night", _INT, nullable=True),
        sa.Column("hrv_weekly_avg", _INT, nullable=True),
        sa.Column("hrv_5min_high", _INT, nullable=True),
        sa.Column("hrv_status", sa.String(24), nullable=True),
        sa.Column("stress_avg", _INT, nullable=True),
        sa.Column("stress_high", _INT, nullable=True),
        sa.Column("stress_medium", _INT, nullable=True),
        sa.Column("stress_low", _INT, nullable=True),
        sa.Column("stress_rest", _INT, nullable=True),
        sa.Column("steps", _INT, nullable=True),
        sa.Column("step_goal", _INT, nullable=True),
        sa.Column("bb_charged", _INT, nullable=True),
        sa.Column("bb_drained", _INT, nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    with op.batch_alter_table("sync_logs") as batch:
        batch.add_column(sa.Column("sleep_days", _INT, nullable=False, server_default="0"))
        batch.add_column(sa.Column("metric_days", _INT, nullable=False, server_default="0"))
        batch.add_column(sa.Column("daily_from", sa.Date(), nullable=True))
        batch.add_column(sa.Column("daily_through", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sync_logs") as batch:
        batch.drop_column("daily_through")
        batch.drop_column("daily_from")
        batch.drop_column("metric_days")
        batch.drop_column("sleep_days")
    op.drop_table("daily_metrics")
    op.drop_table("sleep")
