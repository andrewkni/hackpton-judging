"""Keep an append-only record of organizer corrections."""
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""
        CREATE TABLE batch_corrections (
            batch_id UUID REFERENCES live_batches(id),
            version INTEGER,
            organizer_id UUID NOT NULL REFERENCES organizers(id),
            corrected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            reason TEXT NOT NULL,
            before JSONB NOT NULL,
            after JSONB NOT NULL,
            PRIMARY KEY (batch_id, version)
        )
    """)


def downgrade():
    op.drop_table("batch_corrections")
