"""Create performance test history."""

import sqlalchemy as sa
from alembic import op

revision = "0016_performance_tests"
down_revision = "0015_workout_activity_matches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "performance_tests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sa.String(length=16), nullable=False),
        sa.Column("test_type", sa.String(length=24), nullable=False),
        sa.Column("protocol", sa.String(length=24), nullable=False),
        sa.Column("test_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("raw_results", sa.JSON(), nullable=False),
        sa.Column("reference_value", sa.Float(), nullable=False),
        sa.Column("reference_unit", sa.String(length=16), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "is_validated",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("validated_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "sport IN ('run', 'bike', 'swim')",
            name="ck_performance_tests_sport",
        ),
        sa.CheckConstraint(
            "test_type IN ('run_vma', 'run_lthr', 'bike_ftp', 'swim_css')",
            name="ck_performance_tests_type",
        ),
        sa.CheckConstraint(
            "source IN ('coach', 'club', 'personal')",
            name="ck_performance_tests_source",
        ),
        sa.CheckConstraint(
            "reference_value > 0",
            name="ck_performance_tests_reference_positive",
        ),
    )
    op.create_index(
        "ix_performance_tests_sport",
        "performance_tests",
        ["sport"],
    )
    op.create_index(
        "ix_performance_tests_test_type",
        "performance_tests",
        ["test_type"],
    )
    op.create_index(
        "ix_performance_tests_test_date",
        "performance_tests",
        ["test_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_performance_tests_test_date", table_name="performance_tests")
    op.drop_index("ix_performance_tests_test_type", table_name="performance_tests")
    op.drop_index("ix_performance_tests_sport", table_name="performance_tests")
    op.drop_table("performance_tests")
