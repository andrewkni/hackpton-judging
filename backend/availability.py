"""Shared building availability for read-only judge polls."""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select

from dashboard_cache import building_cache, dashboard_cache
from models.live import LiveBatch, LiveVisit
from models.team import Team
from models.venue import Room, VenueTable
from perf import count, stage


def team_summary(event_id, building_id, *columns):
    return (
        select(Team.id, *columns,
               func.count(LiveVisit.review_slot).filter(LiveBatch.state == "submitted").label("submitted"),
               func.count().filter(LiveBatch.state == "active", LiveVisit.outcome == "evaluated").label("pending"),
               func.bool_or(LiveVisit.held).label("held"))
        .select_from(Team).join(Team.location).join(VenueTable.room)
        .outerjoin(LiveVisit, LiveVisit.team_id == Team.id)
        .outerjoin(LiveBatch, LiveBatch.id == LiveVisit.batch_id)
        .where(Team.event_id == event_id, Team.status == "active", Room.building_id == building_id)
        .group_by(Team.id)
    )


@dataclass(frozen=True)
class BuildingAvailability:
    available: frozenset[UUID]
    remaining: frozenset[UUID]
    complete: bool
    awaiting: bool


def build_availability(session, event_id, building_id, target):
    # Count occupied slots even if the review target was reduced.
    count("availability_cache_rebuilds")
    with stage("availability_rebuild"):
        rows = session.execute(team_summary(
            event_id, building_id, func.count(LiveVisit.review_slot).label("occupied")
        )).all()
        remaining = [t for t in rows if t.submitted < target]
        return BuildingAvailability(
            available=frozenset(t.id for t in remaining if not t.held and t.occupied < target),
            remaining=frozenset(t.id for t in remaining),
            complete=bool(rows) and not remaining,
            awaiting=bool(remaining) and all(t.submitted + t.pending >= target for t in remaining),
        )


def poll_status(session, event, judge, batch_size, *, has_history):
    target = event.target_reviews_per_team
    cache = building_cache(dashboard_cache(event.id), judge.building_id, target)
    count("availability_cache_reads")
    snapshot = cache.read(lambda: build_availability(session, event.id, judge.building_id, target))
    if snapshot.complete:
        return "building_complete"
    if snapshot.awaiting:
        return "awaiting_submissions"
    if len(snapshot.remaining) < batch_size:
        return "insufficient_teams"

    seen = set()
    if has_history:
        # Evaluated and absent visits still count after abandonment.
        seen.update(session.scalars(select(LiveVisit.team_id).join(LiveBatch).where(
            LiveBatch.event_id == event.id, LiveBatch.judge_id == judge.id, LiveVisit.outcome.is_not(None)
        )))

    def enough(ids):
        eligible = 0
        for team_id in ids:
            if team_id not in seen:
                eligible += 1
                if eligible == batch_size:
                    return True
        return False

    if enough(snapshot.available):
        return "ready"
    if enough(snapshot.remaining):
        return "waiting"
    return "insufficient_teams"
