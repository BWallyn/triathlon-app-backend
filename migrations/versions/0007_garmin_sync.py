"""Add activities.garmin_activity_id and sync_logs.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("activities") as batch:
        batch.add_column(sa.Column("garmin_activity_id", sa.BigInteger(), nullable=True))
    op.create_index("ix_activities_garmin_activity_id", "activities", ["garmin_activity_id"], unique=True)

    op.create_table(
        "sync_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("trigger", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("lock_key", sa.String(16), nullable=True),
        sa.Column("activities_added", sa.Integer(), nullable=False),
        sa.Column("activities_linked", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_index("ix_sync_logs_lock_key", "sync_logs", ["lock_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_sync_logs_lock_key", table_name="sync_logs")
    op.drop_table("sync_logs")
    op.drop_index("ix_activities_garmin_activity_id", table_name="activities")
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("garmin_activity_id")
