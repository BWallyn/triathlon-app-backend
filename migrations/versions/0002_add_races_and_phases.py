"""Add races and phases tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "races",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("race_date", sa.Date(), nullable=False),
        sa.Column("distance", sa.String(60), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_index(
        "ix_races_race_date",
        "races",
        ["race_date"],
    )

    op.create_table(
        "phases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("start_day", sa.Date(), nullable=False),
        sa.Column("end_day", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_index(
        "ix_phases_start_day",
        "phases",
        ["start_day"],
    )


def downgrade() -> None:
    op.drop_index("ix_phases_start_day", table_name="phases")
    op.drop_table("phases")

    op.drop_index("ix_races_race_date", table_name="races")
    op.drop_table("races")