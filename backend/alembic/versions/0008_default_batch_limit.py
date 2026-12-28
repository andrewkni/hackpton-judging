"""Default new events to four batches without changing existing events."""
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.alter_column("events", "max_batches_per_judge", server_default="4")


def downgrade():
    op.alter_column("events", "max_batches_per_judge", server_default="5")
