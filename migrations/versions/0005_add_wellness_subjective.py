"""Add subjective wellness scores (motivation, soreness, sleep quality).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("wellness") as batch:
        batch.add_column(sa.Column("motivation", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("soreness", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("sleep_quality", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("wellness") as batch:
        batch.drop_column("sleep_quality")
        batch.drop_column("soreness")
        batch.drop_column("motivation")