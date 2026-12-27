"""Create events, buildings, rooms and teams."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE events (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            name VARCHAR NOT NULL,
            status VARCHAR DEFAULT 'setup' NOT NULL,
            max_batches_per_judge INTEGER DEFAULT '5' NOT NULL,
            PRIMARY KEY (id),
            CHECK (status IN ('setup', 'live', 'closed')),
            CHECK (max_batches_per_judge > 0)
        )
    """)
    op.execute("""
        CREATE TABLE buildings (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            event_id UUID NOT NULL,
            name VARCHAR NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (event_id, name),
            UNIQUE (event_id, id),
            FOREIGN KEY(event_id) REFERENCES events (id)
        )
    """)
    op.execute("""
        CREATE TABLE rooms (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            event_id UUID NOT NULL,
            building_id UUID NOT NULL,
            name VARCHAR NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(event_id, building_id) REFERENCES buildings (event_id, id),
            UNIQUE (building_id, name),
            UNIQUE (event_id, building_id, id)
        )
    """)
    op.execute("""
        CREATE TABLE teams (
            id UUID DEFAULT gen_random_uuid() NOT NULL,
            event_id UUID NOT NULL,
            building_id UUID NOT NULL,
            room_id UUID NOT NULL,
            team_number INTEGER NOT NULL,
            project_name VARCHAR NOT NULL,
            table_number INTEGER NOT NULL,
            description VARCHAR,
            status VARCHAR DEFAULT 'active' NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(event_id, building_id, room_id) REFERENCES rooms (event_id, building_id, id),
            UNIQUE (event_id, team_number),
            UNIQUE (event_id, table_number),
            CHECK (team_number > 0 AND table_number > 0),
            CHECK (status IN ('active', 'paused', 'withdrawn'))
        )
    """)


def downgrade():
    op.drop_table("teams")
    op.drop_table("rooms")
    op.drop_table("buildings")
    op.drop_table("events")
