"""Add activities.hr_frozen_s.

Revision ID: 0013_hr_frozen
Revises: 0012_meals
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_hr_frozen"
down_revision = "0012_meals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("activities") as batch:
        batch.add_column(sa.Column("hr_frozen_s", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("hr_frozen_s")
