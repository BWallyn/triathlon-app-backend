
"""Enrich planned workouts with training targets and metadata."""

import sqlalchemy as sa
from alembic import op

revision = "0014_planned_workouts"
down_revision = "0013_hr_frozen"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("planned_workouts") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch.add_column(sa.Column("target_duration_min", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("target_distance_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("intensity", sa.String(24), nullable=True))
        batch.add_column(sa.Column("objective", sa.String(200), nullable=True))

        batch.add_column(
            sa.Column(
                "priority",
                sa.String(16),
                nullable=False,
                server_default="normal",
            )
        )
        batch.add_column(
            sa.Column(
                "source",
                sa.String(16),
                nullable=False,
                server_default="personal",
            )
        )
        batch.add_column(
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="planned",
            )
        )

        batch.add_column(sa.Column("phase_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_planned_workouts_phase_id_phases",
            "phases",
            ["phase_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(
            "ix_planned_workouts_phase_id",
            ["phase_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("planned_workouts") as batch:
        batch.drop_index("ix_planned_workouts_phase_id")
        batch.drop_constraint(
            "fk_planned_workouts_phase_id_phases",
            type_="foreignkey",
        )
        batch.drop_column("phase_id")
        batch.drop_column("status")
        batch.drop_column("source")
        batch.drop_column("priority")
        batch.drop_column("objective")
        batch.drop_column("intensity")
        batch.drop_column("target_distance_m")
        batch.drop_column("target_duration_min")
        batch.drop_column("description")
