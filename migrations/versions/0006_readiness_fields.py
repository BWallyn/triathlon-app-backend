"""Add wellness.fatigue, wellness.stress and wellness.hrv_avg7_ms.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("wellness") as batch:
        batch.add_column(sa.Column("fatigue", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("stress", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("hrv_avg7_ms", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("wellness") as batch:
        batch.drop_column("hrv_avg7_ms")
        batch.drop_column("stress")
        batch.drop_column("fatigue")
