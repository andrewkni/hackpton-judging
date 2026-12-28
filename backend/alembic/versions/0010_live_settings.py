"""Check current limits on new assignments without invalidating existing visits."""
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.execute("""
        CREATE OR REPLACE FUNCTION check_visit_limits() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            target integer;
        BEGIN
            SELECT e.target_reviews_per_team INTO target
            FROM events e JOIN live_batches b ON b.event_id = e.id WHERE b.id = NEW.batch_id;

            -- A correction or absence can change the slot for a visit that
            -- predates a smaller batch size. Its original position stays valid.
            IF (TG_OP = 'INSERT' OR NEW.position IS DISTINCT FROM OLD.position
                    OR NEW.batch_id IS DISTINCT FROM OLD.batch_id) AND NEW.position > 5 THEN
                RAISE EXCEPTION 'Visit exceeds batch size' USING ERRCODE = '23514';
            END IF;
            IF NEW.review_slot IS NOT NULL AND (TG_OP = 'INSERT'
                    OR NEW.review_slot IS DISTINCT FROM OLD.review_slot
                    OR NEW.batch_id IS DISTINCT FROM OLD.batch_id) THEN
                IF NEW.review_slot > target OR (
                    SELECT count(*) FROM live_visits v WHERE v.team_id = NEW.team_id
                    AND v.batch_id <> NEW.batch_id AND v.review_slot IS NOT NULL
                ) >= target THEN
                    RAISE EXCEPTION 'Visit exceeds review target' USING ERRCODE = '23514';
                END IF;
            END IF;
            RETURN NEW;
        END $$;
    """)
    op.drop_column("events", "projects_per_batch")


def downgrade():
    op.execute("ALTER TABLE events ADD COLUMN projects_per_batch INTEGER NOT NULL DEFAULT 5")
    op.create_check_constraint("batch_size", "events", "projects_per_batch BETWEEN 3 AND 20")
    op.execute("""
        CREATE OR REPLACE FUNCTION check_visit_limits() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM events e JOIN live_batches b ON b.event_id = e.id
                WHERE b.id = NEW.batch_id AND
                    (NEW.review_slot > e.target_reviews_per_team OR NEW.position > e.projects_per_batch)
            ) THEN
                RAISE EXCEPTION 'Visit exceeds event limits' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END $$;
    """)
