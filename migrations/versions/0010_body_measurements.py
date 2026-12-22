"""Add body_measurements and Withings sync state.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

_METRICS = ("fat_free_mass_kg", "fat_ratio_pct", "fat_mass_kg", "muscle_mass_kg",
            "hydration_kg", "bone_mass_kg")


def upgrade() -> None:
    op.create_table(
        "body_measurements",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("measured_at", sa.DateTime(), nullable=False),
        sa.Column("weight_kg", sa.Float(), nullable=False),
        *[sa.Column(name, sa.Float(), nullable=True) for name in _METRICS],
    )
    op.create_index("ix_body_measurements_day", "body_measurements", ["day"])
    with op.batch_alter_table("withings_tokens") as batch:
        batch.add_column(sa.Column("synced_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("last_added", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("last_error", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("withings_tokens") as batch:
        batch.drop_column("last_error")
        batch.drop_column("last_added")
        batch.drop_column("synced_at")
    op.drop_index("ix_body_measurements_day", table_name="body_measurements")
    op.drop_table("body_measurements")