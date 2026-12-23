"""Add food_items.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "food_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_search", sa.String(255), nullable=False),
        sa.Column("brand", sa.String(120), nullable=True),
        sa.Column("barcode", sa.String(32), nullable=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("external_id", sa.String(64), nullable=True),
        sa.Column("unit_type", sa.String(2), nullable=False),
        sa.Column("category", sa.String(120), nullable=True),
        sa.Column("calories", sa.Numeric(10, 3), nullable=True),
        sa.Column("protein", sa.Numeric(10, 3), nullable=True),
        sa.Column("carbohydrates", sa.Numeric(10, 3), nullable=True),
        sa.Column("fat", sa.Numeric(10, 3), nullable=True),
        sa.Column("fiber", sa.Numeric(10, 3), nullable=True),
        sa.Column("sugars", sa.Numeric(10, 3), nullable=True),
        sa.Column("saturated_fat", sa.Numeric(10, 3), nullable=True),
        sa.Column("sodium", sa.Numeric(10, 3), nullable=True),
        sa.Column("approx_fields", sa.JSON(), nullable=False),
        sa.Column("is_edited", sa.Boolean(), nullable=False),
        sa.Column("archived_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("source", "external_id", name="uq_food_source_external"),
        sa.UniqueConstraint("barcode"),
    )
    op.create_index("ix_food_items_name_search", "food_items", ["name_search"])


def downgrade() -> None:
    op.drop_index("ix_food_items_name_search", table_name="food_items")
    op.drop_table("food_items")
