"""Add meals.

Revision ID: 0012_meals
Revises: f927c16a8bcc
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_meals"
down_revision = "f927c16a8bcc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("slot", sa.String(16), nullable=False),
        sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("eaten", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_meals_day", "meals", ["day"])


def downgrade() -> None:
    op.drop_index("ix_meals_day", table_name="meals")
    op.drop_table("meals")
