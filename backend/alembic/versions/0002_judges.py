"""Add event judge rosters."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "judges",
        sa.Column("id", sa.Uuid(), server_default=sa.func.gen_random_uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("events.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("email", sa.String()),
        sa.Column("building_id", sa.Uuid()),
        sa.Column("checked_in", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.UniqueConstraint("event_id", "email"),
        sa.ForeignKeyConstraint(["event_id", "building_id"], ["buildings.event_id", "buildings.id"]),
    )


def downgrade():
    op.drop_table("judges")
