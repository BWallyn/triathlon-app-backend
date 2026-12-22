"""Add withings_tokens.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "withings_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("userid", sa.String(32), nullable=False),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("refresh_token", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("withings_tokens")
