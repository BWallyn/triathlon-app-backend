"""Create planned workout / activity matches."""

from alembic import op
import sqlalchemy as sa

revision = "0015_workout_activity_matches"
down_revision = "0014_planned_workouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workout_activity_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("planned_workout_id", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="confirmed"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["planned_workout_id"], ["planned_workouts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["activity_id"], ["activities.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("planned_workout_id", "activity_id", name="uq_workout_activity_pair"),
        sa.CheckConstraint("method IN ('automatic', 'manual')", name="ck_workout_match_method"),
        sa.CheckConstraint("status IN ('confirmed', 'rejected')", name="ck_workout_match_status"),
        sa.CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_workout_match_confidence"),
    )
    op.create_index("ix_workout_activity_matches_planned_workout_id", "workout_activity_matches", ["planned_workout_id"])
    op.create_index("ix_workout_activity_matches_activity_id", "workout_activity_matches", ["activity_id"])


def downgrade() -> None:
    op.drop_index("ix_workout_activity_matches_activity_id", table_name="workout_activity_matches")
    op.drop_index("ix_workout_activity_matches_planned_workout_id", table_name="workout_activity_matches")
    op.drop_table("workout_activity_matches")
