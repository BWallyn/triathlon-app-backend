
"""Create versioned training zone sets and zones."""

import sqlalchemy as sa
from alembic import op

revision = "0017_training_zones"
down_revision = "0016_performance_tests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "training_zone_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "test_id",
            sa.Integer(),
            sa.ForeignKey("performance_tests.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("test_type", sa.String(length=24), nullable=False),
        sa.Column("reference_value", sa.Float(), nullable=False),
        sa.Column("reference_unit", sa.String(length=16), nullable=False),
        sa.Column("calculation_method", sa.String(length=120), nullable=False),
        sa.Column("calculation_version", sa.String(length=16), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("activated_at", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_training_zone_sets_test_type",
        "training_zone_sets",
        ["test_type"],
    )
    op.create_index(
        "ix_training_zone_sets_is_active",
        "training_zone_sets",
        ["is_active"],
    )

    op.create_table(
        "training_zones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "zone_set_id",
            sa.Integer(),
            sa.ForeignKey("training_zone_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("lower_bound", sa.Float(), nullable=True),
        sa.Column("upper_bound", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("calculated_lower_bound", sa.Float(), nullable=True),
        sa.Column("calculated_upper_bound", sa.Float(), nullable=True),
        sa.Column(
            "origin",
            sa.String(length=16),
            nullable=False,
            server_default="calculated",
        ),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.UniqueConstraint("zone_set_id", "code", name="uq_training_zone_set_code"),
        sa.CheckConstraint(
            "origin IN ('calculated', 'manual')",
            name="ck_training_zones_origin",
        ),
    )
    op.create_index(
        "ix_training_zones_zone_set_id",
        "training_zones",
        ["zone_set_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_training_zones_zone_set_id", table_name="training_zones")
    op.drop_table("training_zones")
    op.drop_index("ix_training_zone_sets_is_active", table_name="training_zone_sets")
    op.drop_index("ix_training_zone_sets_test_type", table_name="training_zone_sets")
    op.drop_table("training_zone_sets")
