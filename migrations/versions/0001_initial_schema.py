"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _existing_tables() -> set[str]:
    if op.get_context().as_sql:  # `--sql` mode: no connection to inspect
        return set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    # A local database created before Alembic (by create_all) already has these tables:
    # skip those so the first `upgrade` simply adopts it instead of failing.
    existing = _existing_tables()

    if "activities" not in existing:
        op.create_table(
            "activities",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("file_hash", sa.String(64), nullable=False),
            sa.Column("start_time", sa.DateTime(), nullable=False),
            sa.Column("sport", sa.String(16), nullable=False),
            sa.Column("sub_sport", sa.String(48), nullable=True),
            sa.Column("indoor", sa.Boolean(), nullable=False),
            sa.Column("duration_s", sa.Float(), nullable=False),
            sa.Column("distance_m", sa.Float(), nullable=True),
            sa.Column("ascent_m", sa.Float(), nullable=True),
            sa.Column("avg_hr", sa.Float(), nullable=True),
            sa.Column("max_hr", sa.Float(), nullable=True),
            sa.Column("avg_power", sa.Float(), nullable=True),
            sa.Column("norm_power", sa.Float(), nullable=True),
            sa.Column("decoupling_pct", sa.Float(), nullable=True),
            sa.Column("decoupling_basis", sa.String(8), nullable=True),
            sa.Column("rpe", sa.Integer(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
        )
        op.create_index("ix_activities_file_hash", "activities", ["file_hash"], unique=True)
        op.create_index("ix_activities_start_time", "activities", ["start_time"])

    if "wellness" not in existing:
        op.create_table(
            "wellness",
            sa.Column("day", sa.Date(), primary_key=True),
            sa.Column("resting_hr", sa.Float(), nullable=True),
            sa.Column("hrv_ms", sa.Float(), nullable=True),
            sa.Column("sleep_hours", sa.Float(), nullable=True),
            sa.Column("body_battery", sa.Float(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
        )

    if "athlete_settings" not in existing:
        op.create_table(
            "athlete_settings",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("hr_max", sa.Float(), nullable=True),
            sa.Column("hr_rest", sa.Float(), nullable=True),
            sa.Column("lthr", sa.Float(), nullable=True),
            sa.Column("trimp_b", sa.Float(), nullable=True),
            sa.Column("ftp_w", sa.Float(), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("athlete_settings")
    op.drop_table("wellness")
    op.drop_index("ix_activities_start_time", table_name="activities")
    op.drop_index("ix_activities_file_hash", table_name="activities")
    op.drop_table("activities")
