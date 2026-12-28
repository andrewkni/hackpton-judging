"""Add live judging batches, reservations, and organizer pause controls."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"


def upgrade():
    op.add_column("judges", sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "live_batches",
        sa.Column("id", sa.Uuid(), server_default=sa.func.gen_random_uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("events.id"), nullable=False),
        sa.Column("judge_id", sa.Uuid(), sa.ForeignKey("judges.id"), nullable=False),
        sa.Column("state", sa.String(), server_default="active", nullable=False),
        sa.Column("version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("abandoned_by", sa.Uuid(), sa.ForeignKey("organizers.id")),
        sa.CheckConstraint("state IN ('active', 'submitted', 'abandoned')", name="live_batch_state"),
    )
    op.create_index("ix_live_batches_event_id", "live_batches", ["event_id"])
    op.create_index("uq_live_active_judge", "live_batches", ["judge_id"], unique=True,
                    postgresql_where=sa.text("state = 'active'"))
    op.create_table(
        "live_visits",
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("live_batches.id"), primary_key=True),
        sa.Column("team_id", sa.Uuid(), sa.ForeignKey("teams.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String()),
        sa.Column("rank", sa.Integer()),
        sa.Column("held", sa.Boolean(), nullable=False),
        sa.Column("review_slot", sa.Integer()),
        sa.UniqueConstraint("batch_id", "position", name="uq_live_visit_position"),
        sa.UniqueConstraint("team_id", "review_slot", name="uq_live_team_review_slot"),
        sa.CheckConstraint("position BETWEEN 1 AND 5", name="live_visit_position"),
        sa.CheckConstraint("review_slot BETWEEN 1 AND 3", name="live_review_slot"),
        sa.CheckConstraint("NOT held OR review_slot IS NOT NULL", name="live_hold_has_slot"),
        sa.CheckConstraint("outcome IN ('evaluated', 'absent')", name="live_visit_outcome"),
        sa.CheckConstraint("rank IS NULL OR (rank BETWEEN 1 AND 3 AND outcome IS NOT NULL AND outcome = 'evaluated')",
                           name="live_visit_rank"),
        sa.UniqueConstraint("batch_id", "rank", name="uq_live_batch_rank", deferrable=True, initially="DEFERRED"),
    )
    op.create_index("uq_live_team_reservation", "live_visits", ["team_id"], unique=True,
                    postgresql_where=sa.text("held"))


def downgrade():
    op.drop_table("live_visits")
    op.drop_table("live_batches")
    op.drop_column("judges", "paused")
