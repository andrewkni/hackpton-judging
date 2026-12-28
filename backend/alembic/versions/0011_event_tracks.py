"""Add event-level main and sponsor track lists."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"


def upgrade():
    op.add_column("events", sa.Column(
        "main_tracks", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    ))
    op.add_column("events", sa.Column(
        "sponsor_tracks", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    ))


def downgrade():
    op.drop_column("events", "sponsor_tracks")
    op.drop_column("events", "main_tracks")
