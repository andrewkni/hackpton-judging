"""Record when an organizer enters judge batch results."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("ALTER TABLE live_batches ADD COLUMN organizer_updated_by UUID REFERENCES organizers(id)")


def downgrade():
    op.execute("ALTER TABLE live_batches DROP COLUMN organizer_updated_by")
