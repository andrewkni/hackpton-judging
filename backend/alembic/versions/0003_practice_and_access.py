"""Add practice rounds, owner sign-in, and judge access."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "practice_rounds",
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("events.id"), primary_key=True),
        sa.Column("is_open", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "practice_attempts",
        sa.Column("judge_id", sa.Uuid(), sa.ForeignKey("judges.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("practice_rounds.event_id"), nullable=False),
        sa.Column("projects", JSONB(), nullable=False),
        sa.Column("outcomes", JSONB(), nullable=False),
        sa.Column("ranking", JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_practice_attempts_event_id", "practice_attempts", ["event_id"])

    op.create_table(
        "organizers",
        sa.Column("id", sa.Uuid(), server_default=sa.func.gen_random_uuid(), primary_key=True),
        sa.Column("email", sa.String(), nullable=False, unique=True),
        sa.Column("username", sa.String()),
        sa.Column("password_hash", sa.String()),
        sa.Column("is_owner", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False),
        sa.Column("retry_after", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("username", name="uq_organizers_username"),
    )
    op.create_table(
        "organizer_events",
        sa.Column("organizer_id", sa.Uuid(), sa.ForeignKey("organizers.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("owns_event", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index("ix_organizer_events_event_id", "organizer_events", ["event_id"])
    op.create_table(
        "organizer_sessions",
        sa.Column("digest", sa.String(), primary_key=True),
        sa.Column("organizer_id", sa.Uuid(), sa.ForeignKey("organizers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organizer_sessions_organizer_id", "organizer_sessions", ["organizer_id"])

    op.add_column("events", sa.Column(
        "join_code", sa.String(), nullable=False,
        server_default=sa.text("upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 10))"),
    ))
    op.create_unique_constraint("events_join_code_key", "events", ["join_code"])
    for column in ("code_digest", "session_digest"):
        op.add_column("judges", sa.Column(column, sa.String()))
        op.create_unique_constraint(f"judges_{column}_key", "judges", [column])
    for column in ("code_expires_at", "session_expires_at"):
        op.add_column("judges", sa.Column(column, sa.DateTime(timezone=True)))
    op.add_column("judges", sa.Column("encrypted_code", sa.String()))
    op.create_table(
        "judge_login_limits",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("judge_login_limits")
    for column in ("code_digest", "session_digest"):
        op.drop_constraint(f"judges_{column}_key", "judges", type_="unique")
        op.drop_column("judges", column)
    for column in ("code_expires_at", "session_expires_at", "encrypted_code"):
        op.drop_column("judges", column)
    op.drop_constraint("events_join_code_key", "events", type_="unique")
    op.drop_column("events", "join_code")

    op.drop_table("organizer_sessions")
    op.drop_table("organizer_events")
    op.drop_table("organizers")
    op.drop_table("practice_attempts")
    op.drop_table("practice_rounds")
