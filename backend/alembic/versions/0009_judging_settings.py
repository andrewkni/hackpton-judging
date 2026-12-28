"""Set per-event targets and batch sizes, preserving judging already underway."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"


def upgrade():
    op.alter_column("events", "max_batches_per_judge", server_default="5")
    op.add_column("events", sa.Column("target_reviews_per_team", sa.Integer(), nullable=False, server_default="4"))
    op.add_column("events", sa.Column("projects_per_batch", sa.Integer(), nullable=False, server_default="5"))
    op.execute("UPDATE events SET target_reviews_per_team = 3 WHERE status IN ('live', 'closed')")
    op.create_check_constraint("review_target", "events", "target_reviews_per_team > 0")
    op.create_check_constraint("batch_size", "events", "projects_per_batch BETWEEN 3 AND 20")
    op.drop_constraint("live_visit_position", "live_visits", type_="check")
    op.drop_constraint("live_review_slot", "live_visits", type_="check")
    op.create_check_constraint("live_visit_position", "live_visits", "position BETWEEN 1 AND 20")
    op.create_check_constraint("live_review_slot", "live_visits", "review_slot > 0")
    # Keep a database backstop on top of the allocator's event lock.
    op.execute("""
        CREATE FUNCTION check_visit_limits() RETURNS trigger LANGUAGE plpgsql AS $$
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
    op.execute("""
        CREATE TRIGGER enforce_visit_limits BEFORE INSERT OR UPDATE OF review_slot, position, batch_id
        ON live_visits FOR EACH ROW EXECUTE FUNCTION check_visit_limits()
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM live_batches b JOIN events e ON b.event_id = e.id
                       WHERE e.projects_per_batch <> 5 OR e.target_reviews_per_team <> 3)
            OR EXISTS (SELECT 1 FROM practice_attempts WHERE jsonb_array_length(projects) <> 5) THEN
                RAISE EXCEPTION 'Existing judging data requires configurable limits';
            END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER enforce_visit_limits ON live_visits")
    op.execute("DROP FUNCTION check_visit_limits()")
    op.drop_constraint("live_visit_position", "live_visits", type_="check")
    op.drop_constraint("live_review_slot", "live_visits", type_="check")
    op.create_check_constraint("live_visit_position", "live_visits", "position BETWEEN 1 AND 5")
    op.create_check_constraint("live_review_slot", "live_visits", "review_slot BETWEEN 1 AND 3")
    op.drop_column("events", "projects_per_batch")
    op.drop_column("events", "target_reviews_per_team")
    op.alter_column("events", "max_batches_per_judge", server_default="4")
