"""Initial schema for events, venue tables and Devpost teams."""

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
            CONSTRAINT uq_room_event UNIQUE (event_id, id),
            UNIQUE (event_id, building_id, id)
        )
    """)
    op.execute("""
        CREATE TABLE venue_tables (
            event_id UUID NOT NULL,
            table_number INTEGER CHECK (table_number > 0),
            room_id UUID NOT NULL,
            PRIMARY KEY (event_id, table_number),
            UNIQUE (event_id, table_number, room_id),
            FOREIGN KEY (event_id, room_id) REFERENCES rooms (event_id, id)
        )
    """)
    op.execute("""
        CREATE TABLE teams (
            id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
            event_id UUID NOT NULL,
            team_number INTEGER NOT NULL,
            project_name VARCHAR NOT NULL,
            table_number INTEGER CHECK (table_number > 0),
            description VARCHAR,
            status VARCHAR DEFAULT 'active' NOT NULL,
            devpost_url TEXT,
            main_track TEXT,
            table_override BOOLEAN DEFAULT false NOT NULL,
            CONSTRAINT fk_team_event FOREIGN KEY (event_id) REFERENCES events (id),
            CONSTRAINT fk_team_table FOREIGN KEY (event_id, table_number)
                REFERENCES venue_tables (event_id, table_number),
            UNIQUE (event_id, table_number),
            CONSTRAINT uq_event_team_number UNIQUE (event_id, team_number),
            CONSTRAINT uq_event_submission UNIQUE (event_id, devpost_url),
            CHECK (status IN ('active', 'paused', 'withdrawn')),
            CONSTRAINT positive_team_number CHECK (team_number > 0),
            CONSTRAINT override_has_table CHECK (NOT table_override OR table_number IS NOT NULL),
            CONSTRAINT submission_track CHECK (
                devpost_url IS NULL OR (main_track IS NOT NULL AND trim(main_track) <> '')
            )
        )
    """)
    op.execute("""
        CREATE TABLE team_sponsors (
            team_id UUID REFERENCES teams (id) ON DELETE CASCADE,
            track TEXT,
            PRIMARY KEY (team_id, track)
        )
    """)


def downgrade():
    op.drop_table("team_sponsors")
    op.drop_table("teams")
    op.drop_table("venue_tables")
    op.drop_table("rooms")
    op.drop_table("buildings")
    op.drop_table("events")
