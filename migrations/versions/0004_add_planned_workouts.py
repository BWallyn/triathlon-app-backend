"""Add planned_workouts table.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "planned_workouts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("sport", sa.String(16), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
    )
    op.create_index("ix_planned_workouts_day", "planned_workouts", ["day"])


def downgrade() -> None:
    op.drop_index("ix_planned_workouts_day", table_name="planned_workouts")
    op.drop_table("planned_workouts")