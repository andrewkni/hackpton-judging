"""Live judging with batch selection and transactional reservations."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session, joinedload, raiseload

from auth import OrganizerAccess, require_organizer
from dashboard_cache import dashboard_cache
from database import get_session
from models.judge import Judge
from models.live import BatchCorrection, LiveBatch, LiveVisit
from models.organizer import Organizer
from models.team import Team
from models.venue import Building, Event, Room, VenueTable
from optimizer import Candidate, select_batch
from perf import stage, timed
from routers.judge_access import judge_session, judge_session_query
from routers.practice import BATCH_SIZE, Progress
from routers.readiness import readiness_report
from routers.venues import require_event

router = APIRouter(prefix="/api/events/{event_id}/live", tags=["Live judging"])
organizer_router = APIRouter(prefix="/api/events/{event_id}/live", dependencies=[Depends(require_organizer)],
                             tags=["Live judging operations"])


class Pause(BaseModel):
    paused: StrictBool


class Abandon(BaseModel):
    batch_id: UUID


class LiveProgress(Progress):
    notes: str | None = Field(default=None, max_length=2000, pattern=r"^[^\x00]*$")


class Correction(LiveProgress):
    reason: str = Field(default="", max_length=500, pattern=r"^[^\x00]*$")


def validate_progress(data: Progress, batch: LiveBatch, submit: bool):
    if len(data.outcomes) != len(batch.visits):
        raise HTTPException(422, "Provide one outcome for each assigned project.")
    evaluated = {index for index, outcome in enumerate(data.outcomes, start=1) if outcome == "evaluated"}
    if len(set(data.ranking)) != len(data.ranking) or set(data.ranking) - evaluated:
        raise HTTPException(422, "Rank distinct evaluated projects only.")
    if submit and (None in data.outcomes or len(data.ranking) != min(3, len(evaluated))):
        raise HTTPException(422, "Finish every visit and rank the required projects before submitting.")


def ballot(batch: LiveBatch):
    return {
        "notes": batch.notes,
        "outcomes": [visit.outcome for visit in batch.visits],
        "ranking": [visit.position for visit in sorted(
            (visit for visit in batch.visits if visit.rank is not None), key=lambda visit: visit.rank
        )],
    }


class Availability:
    """Rules shared by a single judge's scoped queries and the full organizer dashboard."""

    def __init__(self, event: Event):
        self.event = event
        self.by_building = defaultdict(list)
        self.active = {}
        self.completed = Counter()
        self.submitted = Counter()
        self.pending = Counter()
        self.held = {}
        self.seen = defaultdict(set)
        self.slots = defaultdict(set)

    def next_slot(self, team_id: UUID):
        occupied = self.slots[team_id]
        # After a target reduction, high-numbered slots still count, even
        # when a lower slot was freed by an absence or correction.
        if len(occupied) >= self.event.target_reviews_per_team:
            name = self.teams[team_id].project_name
            raise HTTPException(409, f"{name} has reached its review limit including reserved reviews.")
        return next(slot for slot in range(1, len(occupied) + 2) if slot not in occupied)

    @timed("eligibility_ms")
    def candidates(self, judge: Judge, *, limit: int | None = None):
        eligible = []
        seen = self.seen[judge.id]
        target = self.event.target_reviews_per_team
        for team in self.by_building.get(judge.building_id, ()):
            team_id = team.id
            if team_id in seen or team_id in self.held or len(self.slots[team_id]) >= target:
                continue
            eligible.append(team)
            if len(eligible) == limit:
                break
        return eligible

    def judge_status(self, judge: Judge, candidates=None):
        if self.event.status != "live":
            return self.event.status
        if judge.id in self.active:
            return "judging"
        if judge.paused:
            return "paused"
        if not judge.checked_in:
            return "not_checked_in"
        if judge.building_id is None:
            return "needs_building"
        if self.completed[judge.id] >= self.event.max_batches_per_judge:
            return "workload_limit"
        # Status only needs one batch. Assignment supplies the full list for selection.
        eligible = self.candidates(judge, limit=BATCH_SIZE) if candidates is None else candidates
        if len(eligible) >= BATCH_SIZE:
            return "ready"

        teams = self.by_building.get(judge.building_id, ())
        remaining = [team for team in teams if self.submitted[team.id] < self.event.target_reviews_per_team]
        if teams and not remaining:
            return "building_complete"
        if remaining and all(self.submitted[t.id] + self.pending[t.id] >= self.event.target_reviews_per_team for t in remaining):
            return "awaiting_submissions"
        # Reservations may clear, so distinguish a temporary hold from too few possible visits.
        if sum(team.id not in self.seen[judge.id] for team in remaining) >= BATCH_SIZE:
            return "waiting"
        return "insufficient_teams"


class JudgeAvailability(Availability):
    """Read one judge's history and one summary row per active team in their building."""

    @timed("availability_ms")
    def __init__(self, session: Session, event: Event, judge: Judge, *, status_only=False):
        super().__init__(event)
        with stage("batch_states"):
            states = session.scalars(select(LiveBatch.state).where(
                LiveBatch.event_id == event.id, LiveBatch.judge_id == judge.id
            ).order_by(LiveBatch.assigned_at, LiveBatch.id)).all()
        self.last_state = states[-1] if states else None
        self.has_active_batch = "active" in states
        self.opening = False
        self.completed[judge.id] = states.count("submitted")
        if (self.has_active_batch or event.status != "live" or judge.paused or not judge.checked_in or judge.building_id is None
                or self.completed[judge.id] >= event.max_batches_per_judge):
            return

        # Before the first release, every previously assigned team is still
        # held. All unvisited teams have zero load and no overlapping history.
        # Check both conditions in one statement, including for unlocked reads.
        if not states:
            with stage("team_summary"):
                released = select(LiveVisit.batch_id).join(LiveBatch).where(
                    LiveBatch.event_id == event.id, LiveVisit.held.is_(False)
                ).exists()
                visited = select(LiveVisit.team_id).where(LiveVisit.team_id == Team.id).exists()
                opening = (
                    select(Team.id, Team.team_number, Team.table_number, Team.project_name)
                    .select_from(Team).join(Team.location).join(VenueTable.room)
                    .where(Team.event_id == event.id, Team.status == "active",
                           Room.building_id == judge.building_id, ~released, ~visited)
                    .order_by(Team.table_number, Team.team_number)
                )
                untouched = session.execute(opening.limit(BATCH_SIZE) if status_only else opening).all()
            if len(untouched) >= BATCH_SIZE:
                with stage("availability_build"):
                    self.opening = True
                    self.teams = {team.id: team for team in untouched}
                    self.by_building[judge.building_id] = untouched
                return

        # Count occupied slots even above a reduced target. A first excused
        # absence has no slot, but still counts as seen (as do abandoned visits).
        with stage("team_summary"):
            query = (
                select(Team.id, Team.team_number, Team.table_number, Team.project_name,
                       func.count(LiveVisit.review_slot).filter(LiveBatch.state == "submitted").label("submitted"),
                       func.count().filter(LiveBatch.state == "active", LiveVisit.outcome == "evaluated").label("pending"),
                       func.bool_or(LiveVisit.held).label("held"),
                       func.bool_or((LiveBatch.judge_id == judge.id) & LiveVisit.outcome.is_not(None)).label("seen"),
                       func.array_agg(LiveVisit.review_slot).filter(LiveVisit.review_slot.is_not(None)).label("slots"))
                .select_from(Team).join(Team.location).join(VenueTable.room)
                .outerjoin(LiveVisit, LiveVisit.team_id == Team.id)
                .outerjoin(LiveBatch, LiveBatch.id == LiveVisit.batch_id)
                .where(Team.event_id == event.id, Team.status == "active", Room.building_id == judge.building_id)
                .group_by(Team.id).order_by(Team.table_number, Team.team_number)
            )
            rows = session.execute(query).all()
        with stage("availability_build"):
            self.teams = {}
            for team in rows:
                self.teams[team.id] = team
                self.by_building[judge.building_id].append(team)
                self.submitted[team.id] = team.submitted
                self.pending[team.id] = team.pending
                self.slots[team.id] = set(team.slots or ())
                if team.held:
                    self.held[team.id] = True
                if team.seen:
                    self.seen[judge.id].add(team.id)

    def idle_view(self, judge: Judge, status: str):
        return {
            "event_name": self.event.name, "judge_name": judge.name, "status": status,
            "paused": judge.paused, "attempt": None, "last_batch_state": self.last_state,
        }


class EventBatches(Availability):
    @timed("rebuild_ms")
    def __init__(self, session: Session, event: Event):
        super().__init__(event)
        teams = session.scalars(
            select(Team).where(Team.event_id == event.id).options(raiseload(Team.entries))
            .order_by(Team.table_number, Team.team_number)
        )
        self.teams = {team.id: team for team in teams}
        for team in self.teams.values():
            if team.status == "active" and team.building_id is not None:
                self.by_building[team.building_id].append(team)

        self.batch_numbers = {}
        self.absences = defaultdict(list)
        self.submission_order = {}
        self.points = Counter()
        batches = session.scalars(select(LiveBatch).where(LiveBatch.event_id == event.id)
                                  .options(joinedload(LiveBatch.visits))
                                  .order_by(LiveBatch.assigned_at, LiveBatch.id)).unique()
        for batch in batches:
            self.batch_numbers[batch.id] = self.completed[batch.judge_id] + 1
            if batch.state == "active":
                self.active[batch.judge_id] = batch
            if batch.state == "submitted":
                self.completed[batch.judge_id] += 1
                self.submission_order[batch.id] = (batch.ended_at or batch.assigned_at, batch.id)
            for visit in batch.visits:
                if visit.outcome is not None:
                    self.seen[batch.judge_id].add(visit.team_id)
                if visit.review_slot is not None:
                    self.slots[visit.team_id].add(visit.review_slot)
                if visit.held:
                    self.held[visit.team_id] = visit
                if visit.outcome == "evaluated" and batch.state == "active":
                    self.pending[visit.team_id] += 1
                if batch.state == "submitted" and visit.outcome == "absent":
                    self.absences[visit.team_id].append(visit)
                # Submitted absences retain a slot only when they count as a zero.
                if batch.state == "submitted" and visit.review_slot is not None:
                    self.submitted[visit.team_id] += 1
                    self.points[visit.team_id] += 4 - visit.rank if visit.rank is not None else 0

    def has_earlier_absence(self, visit: LiveVisit):
        order = self.submission_order
        return any(order[v.batch_id] < order[visit.batch_id] for v in self.absences[visit.team_id])

    def correct_slot(self, session: Session, visit: LiveVisit, outcome: str):
        if outcome == visit.outcome:
            return
        others = [v for v in self.absences[visit.team_id] if v.batch_id != visit.batch_id]
        first_other = min(others, key=lambda v: self.submission_order[v.batch_id], default=None)
        if outcome == "absent":
            if self.has_earlier_absence(visit):
                return
            # A newly identified first absence displaces the previous first.
            release = visit
            charge = first_other
        elif visit.review_slot is None:
            # Excuse the next absence unless another historical exemption remains.
            release = first_other if all(v.review_slot is not None for v in others) else None
            charge = visit
        else:
            return
        if release is not None:
            self.slots[visit.team_id].remove(release.review_slot)
            release.review_slot = None
            if charge is not None:
                session.flush()  # Free the unique slot before reusing it.
        if charge is not None:
            charge.review_slot = self.next_slot(visit.team_id)

    def team_availability(self, team: Team):
        if team.status != "active":
            return team.status
        if team.table_number is None:
            return "unassigned"
        if self.submitted[team.id] >= self.event.target_reviews_per_team:
            return "complete"
        if team.id in self.held:
            return "absent_held" if self.held[team.id].outcome == "absent" else "reserved"
        if self.submitted[team.id] + self.pending[team.id] >= self.event.target_reviews_per_team:
            return "at_capacity"
        return "available"

    def batch_view(self, batch: LiveBatch):
        number = self.batch_numbers.get(batch.id, self.completed[batch.judge_id] + 1)
        return batch_payload(batch, number, self.teams)

def batch_payload(batch: LiveBatch, number: int, teams: dict[UUID, Team]):
    visits = batch.visits
    return {
        "id": batch.id, "batch_number": number,
        "state": batch.state, "version": batch.version, **ballot(batch),
        "organizer_entered": batch.organizer_updated_by is not None,
        "assigned_at": batch.assigned_at, "submitted_at": batch.ended_at if batch.state == "submitted" else None,
        "projects": [
            {"name": teams[visit.team_id].project_name, "table": teams[visit.team_id].table_number,
             "room": teams[visit.team_id].location.room.name, "sample": False}
            for visit in visits
        ],
    }


def load_batch_payload(session: Session, event: Event, judge: Judge, batch: LiveBatch):
    # Match the history order even if a concurrent submission finishes during this read.
    completed = select(func.count()).select_from(LiveBatch).where(
        LiveBatch.event_id == event.id, LiveBatch.judge_id == judge.id, LiveBatch.state == "submitted",
        tuple_(LiveBatch.assigned_at, LiveBatch.id) < tuple_(batch.assigned_at, batch.id),
    ).scalar_subquery()
    rows = session.execute(select(Team, completed).where(
        Team.event_id == event.id, Team.id.in_([visit.team_id for visit in batch.visits])
    ).options(raiseload(Team.entries))).all()
    teams = {team.id: team for team, _ in rows}
    number = rows[0][1] + 1
    return batch_payload(batch, number, teams)


@timed("active_view_ms")
def active_view(session: Session, event: Event, judge: Judge, batch: LiveBatch):
    """An active batch takes precedence over pause, workload and availability checks."""
    with stage("payload"):
        return {
            "event_name": event.name, "judge_name": judge.name,
            "status": "judging" if event.status == "live" else event.status,
            "paused": judge.paused, "attempt": load_batch_payload(session, event, judge, batch),
            "last_batch_state": "active",
        }


def active_batch(session: Session, judge: Judge):
    return session.scalar(select(LiveBatch).where(
        LiveBatch.event_id == judge.event_id, LiveBatch.judge_id == judge.id, LiveBatch.state == "active"
    ).options(joinedload(LiveBatch.visits)))


def current_judge_view(session: Session, event: Event, judge: Judge):
    batch = active_batch(session, judge)
    if batch is not None:
        return active_view(session, event, judge, batch)
    return idle_judge_view(session, event, judge)


def idle_judge_view(session: Session, event: Event, judge: Judge):
    state = JudgeAvailability(session, event, judge, status_only=True)
    if state.has_active_batch:
        # A concurrent assignment committed after the first lookup.
        batch = active_batch(session, judge)
        if batch is not None:
            return active_view(session, event, judge, batch)
        state = JudgeAvailability(session, event, judge, status_only=True)
    return state.idle_view(judge, state.judge_status(judge))


def lock_event(session: Session, event_id: UUID, *, shared=False):
    event = session.get(Event, event_id, with_for_update={"read": True} if shared else True,
                        execution_options={"perf_event_lock": True})
    if event is None or event.archived:
        raise HTTPException(404, "Event not found")
    return event


def editable_event(session: Session, event_id: UUID):
    event = lock_event(session, event_id)
    if event.status == "closed":
        raise HTTPException(409, "Judging is closed.")
    return event


def event_record(session: Session, model, event_id: UUID, record_id: UUID):
    record = session.get(model, record_id)
    if record is None or record.event_id != event_id:
        raise HTTPException(404, "Record not found in this event.")
    return record


def authenticated_judge(session: Session, event_id: UUID, request: Request):
    judge = judge_session(session, request, event_id, datetime.now(timezone.utc))
    if judge is None:
        raise HTTPException(401, "Sign in with the event ID and your personal code.")
    return judge


@organizer_router.post("/start")
def start(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        event = editable_event(session, event_id)
        if event.status == "setup":
            report = readiness_report(session, event)
            if not report.ready:
                raise HTTPException(409, "Resolve the readiness blockers before starting live judging.")
            event.status = "live"
    return {"event_status": "live"}


@organizer_router.post("/end")
def end_judging(event_id: UUID, session: Session = Depends(get_session)):
    # Serialize the cutoff with assignments and submissions. Preserve drafts so
    # reopening can resume each judge's batch without changing submitted scores.
    with session.begin():
        event = lock_event(session, event_id)
        if event.status == "setup":
            raise HTTPException(409, "Judging has not started.")
        event.status = "closed"
    return {"event_status": "closed"}


@organizer_router.post("/reopen")
def reopen_judging(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        event = lock_event(session, event_id)
        if event.status == "setup":
            raise HTTPException(409, "Start judging from the readiness check.")
        event.status = "live"
    return {"event_status": "live"}


@organizer_router.get("/dashboard")
def dashboard(event_id: UUID, response: Response, session: Session = Depends(get_session), poll: bool = False):
    response.headers["Cache-Control"] = "no-store"
    if poll:
        # Authorization has completed and released its connection before waiting.
        data = dashboard_cache(event_id).read(lambda: build_dashboard(session, event_id))
    else:
        data = build_dashboard(session, event_id)
    return {**data, "server_time": datetime.now(timezone.utc)}


def build_dashboard(session: Session, event_id: UUID):
    event = require_event(session, event_id)
    data = EventBatches(session, event)
    buildings = {building.id: building.name for building in
                 session.scalars(select(Building).where(Building.event_id == event_id))}
    judges = session.scalars(select(Judge).where(Judge.event_id == event_id, Judge.checked_in | Judge.paused)
                             .order_by(Judge.name, Judge.id))

    rows = []
    for judge in judges:
        batch = data.active.get(judge.id)
        rows.append({
            "id": judge.id, "name": judge.name, "building": buildings.get(judge.building_id),
            "status": data.judge_status(judge), "paused": judge.paused, "checked_in": judge.checked_in,
            "completed_batches": data.completed[judge.id], "batch_limit": event.max_batches_per_judge,
            "batch": {
                "id": batch.id, "assigned_at": batch.assigned_at,
                "resolved": sum(visit.outcome is not None for visit in batch.visits), "size": len(batch.visits),
            } if batch else None,
        })

    return {
        "event_status": event.status, "judges": rows,
        "target_reviews_per_team": event.target_reviews_per_team,
        "teams": [
            {"id": team.id, "name": team.project_name, "main_track": team.main_track,
             "building": buildings.get(team.building_id),
             "table": team.table_number, "status": team.status, "availability": data.team_availability(team),
             "submitted": data.submitted[team.id], "absences": len(data.absences[team.id]),
             "pending": data.pending[team.id], "points": data.points[team.id]}
            for team in data.teams.values()
        ],
    }


@organizer_router.get("/batch-log")
def batch_log(event_id: UUID, response: Response, session: Session = Depends(get_session)):
    require_event(session, event_id)
    response.headers["Cache-Control"] = "no-store"
    edited = select(BatchCorrection.batch_id).where(BatchCorrection.batch_id == LiveBatch.id).exists()
    rows = session.execute(
        select(LiveBatch.id, LiveBatch.judge_id, Judge.name.label("judge_name"), LiveBatch.assigned_at,
               LiveBatch.ended_at, LiveBatch.state, LiveBatch.notes, edited.label("edited"),
               LiveBatch.organizer_updated_by.is_not(None).label("organizer_entered"))
        .join(Judge, Judge.id == LiveBatch.judge_id)
        .where(LiveBatch.event_id == event_id)
        .order_by(LiveBatch.assigned_at, LiveBatch.id)
    ).mappings()
    entries = {}
    completed = Counter()
    for row in rows:
        entries[row.id] = dict(row, batch_number=completed[row.judge_id] + 1, projects=[])
        if row.state == "submitted":
            completed[row.judge_id] += 1
    projects = session.execute(
        select(LiveVisit.batch_id, Team.project_name, Team.table_number)
        .join(Team, Team.id == LiveVisit.team_id).where(Team.event_id == event_id)
        .order_by(LiveVisit.position)
    )
    for batch_id, name, table in projects:
        if batch_id in entries:
            entries[batch_id]["projects"].append({"name": name, "table": table})
    return list(reversed(entries.values()))


def batch_details(session: Session, state: EventBatches, batch: LiveBatch):
    history = session.execute(
        select(BatchCorrection, Organizer.username, Organizer.email)
        .join(Organizer, Organizer.id == BatchCorrection.organizer_id)
        .where(BatchCorrection.batch_id == batch.id).order_by(BatchCorrection.version.desc())
    )
    return {
        **state.batch_view(batch),
        "judge_name": session.get(Judge, batch.judge_id).name,
        "prior_absence": [batch.state == "submitted" and state.has_earlier_absence(v) for v in batch.visits],
        "points": [(4 - v.rank if v.rank else 0)
                   if batch.state == "submitted" and v.review_slot is not None else None for v in batch.visits],
        "history": [
            {"organizer": username or email, "corrected_at": change.corrected_at,
             "reason": change.reason, "before": change.before, "after": change.after}
            for change, username, email in history
        ],
    }


@organizer_router.get("/batch-log/{batch_id}")
def read_batch(event_id: UUID, batch_id: UUID, response: Response, session: Session = Depends(get_session)):
    response.headers["Cache-Control"] = "no-store"
    event = require_event(session, event_id)
    batch = event_record(session, LiveBatch, event_id, batch_id)
    return batch_details(session, EventBatches(session, event), batch)


@organizer_router.patch("/batch-log/{batch_id}")
def correct_batch(event_id: UUID, batch_id: UUID, data: Correction,
                  access: OrganizerAccess = Depends(require_organizer), session: Session = Depends(get_session)):
    with session.begin():
        # Closed events still accept audited corrections. Serialize with new assignments.
        event = lock_event(session, event_id)
        batch = event_record(session, LiveBatch, event_id, batch_id)
        if event.status not in ("live", "closed") or batch.state != "submitted":
            raise HTTPException(409, "Only submitted batches can be corrected.")
        if data.version != batch.version:
            raise HTTPException(409, "Another organizer edited this batch. Reload it before making changes.")
        validate_progress(data, batch, submit=True)
        state = EventBatches(session, event)
        before = ballot(batch)
        ranks = {position: rank for rank, position in enumerate(data.ranking, start=1)}
        for visit, outcome in zip(batch.visits, data.outcomes, strict=True):
            state.correct_slot(session, visit, outcome)
            visit.outcome = outcome
            visit.rank = ranks.get(visit.position)
        if data.notes is not None:
            batch.notes = data.notes
        after = ballot(batch)
        if after != before:
            batch.version += 1
            session.add(BatchCorrection(batch_id=batch.id, version=batch.version, organizer_id=access.account_id,
                                        reason=data.reason.strip(), before=before, after=after))
            session.flush()
        return batch_details(session, state, batch)


@organizer_router.post("/judges/{judge_id}/pause")
def pause_judge(event_id: UUID, judge_id: UUID, data: Pause, session: Session = Depends(get_session)):
    with session.begin():
        editable_event(session, event_id)
        judge = event_record(session, Judge, event_id, judge_id)
        judge.paused = data.paused
    return {"paused": data.paused}


@organizer_router.post("/teams/{team_id}/pause")
def pause_team(event_id: UUID, team_id: UUID, data: Pause, session: Session = Depends(get_session)):
    with session.begin():
        editable_event(session, event_id)
        team = event_record(session, Team, event_id, team_id)
        if team.status == "withdrawn":
            raise HTTPException(409, "Withdrawn teams cannot be paused or resumed.")
        team.status = "paused" if data.paused else "active"
    return {"paused": data.paused}


@organizer_router.post("/judges/{judge_id}/abandon")
def abandon(event_id: UUID, judge_id: UUID, data: Abandon,
            access: OrganizerAccess = Depends(require_organizer), session: Session = Depends(get_session)):
    with session.begin():
        event = editable_event(session, event_id)
        judge = event_record(session, Judge, event_id, judge_id)
        batch = event_record(session, LiveBatch, event_id, data.batch_id)
        if batch.judge_id != judge.id:
            raise HTTPException(404, "Batch not found for this judge.")
        if batch.state == "abandoned":
            return {"state": "abandoned"}
        if event.status != "live" or batch.state != "active":
            raise HTTPException(409, "This batch is no longer active. Refresh the dashboard.")
        batch.state = "abandoned"
        batch.ended_at = datetime.now(timezone.utc)
        batch.abandoned_by = access.account_id
        batch.version += 1
        judge.paused = True
        for visit in batch.visits:
            visit.held = False
            visit.review_slot = None
    return {"state": "abandoned"}


@router.get("/judge")
def judge_view(event_id: UUID, request: Request, response: Response, session: Session = Depends(get_session)):
    # Read the authenticated judge, event and optional active batch together.
    query = judge_session_query(request, event_id, datetime.now(timezone.utc))
    if query is None:
        raise HTTPException(401, "Sign in with the event ID and your personal code.")
    row = session.execute(
        query.add_columns(Event, LiveBatch).join_from(Judge, Event, Event.id == Judge.event_id)
        .outerjoin_from(Judge, LiveBatch, (LiveBatch.judge_id == Judge.id)
                        & (LiveBatch.event_id == Judge.event_id) & (LiveBatch.state == "active"))
        .options(joinedload(LiveBatch.visits))
    ).unique().one_or_none()
    if row is None:
        raise HTTPException(401, "Sign in with the event ID and your personal code.")
    judge, event, batch = row
    require_event(session, event_id)  # Identity map hit, including the archive check.
    response.headers["Cache-Control"] = "no-store"
    if batch is not None:
        return active_view(session, event, judge, batch)
    return idle_judge_view(session, event, judge)


@timed("prepare_ms")
def prepare_candidates(session, data, eligible):
    with stage("candidate_build"):
        candidates = [
            Candidate(team.team_number, team.table_number, data.submitted[team.id], data.pending[team.id])
            for team in eligible
        ]
        # Only teams currently eligible in this building can overlap a new batch.
        numbers = {team.id: team.team_number for team in eligible}
    with stage("history_query"):
        pairs = [] if data.opening else session.execute(
            select(LiveVisit.batch_id, LiveVisit.team_id).join(LiveBatch)
            .where(LiveBatch.event_id == data.event.id, LiveBatch.state != "abandoned",
                   LiveVisit.team_id.in_(numbers))
        ).all()
    with stage("history_build"):
        previous = defaultdict(list)
        for batch_id, team_id in pairs:
            previous[batch_id].append(numbers[team_id])
        history = [group for group in previous.values() if len(group) >= 2]
    return candidates, history


measured_select = timed("selector_ms")(select_batch)


def assign_batch(session: Session, event: Event, judge: Judge):
    """Both portals call this under the event lock after authorizing the judge."""
    data = JudgeAvailability(session, event, judge)
    with stage("active_batch_lookup"):
        active = active_batch(session, judge) if data.has_active_batch else None
    if active is not None:
        return active_view(session, event, judge, active)
    with stage("readiness"):
        eligible = data.candidates(judge)
        status = data.judge_status(judge, eligible)
    if status != "ready":
        return data.idle_view(judge, status)

    candidates, history = prepare_candidates(session, data, eligible)
    with stage("selection"):
        selected = measured_select(candidates, BATCH_SIZE, history)
    with stage("reservation_build"):
        by_number = {team.team_number: team for team in eligible}
        if (len(selected) != BATCH_SIZE or len(set(selected)) != BATCH_SIZE
                or not set(selected).issubset(by_number)):
            raise HTTPException(500, "The batch selector returned an invalid assignment.")

        batch = LiveBatch(event_id=event.id, judge_id=judge.id, assigned_at=datetime.now(timezone.utc))
        for position, number in enumerate(selected, start=1):
            team = by_number[number]
            slot = data.next_slot(team.id)
            batch.visits.append(LiveVisit(team_id=team.id, position=position, held=True, review_slot=slot))
        session.add(batch)
    with stage("reservation_flush"):
        session.flush()
    return active_view(session, event, judge, batch)


@router.post("/judge/batch")
def assign(event_id: UUID, request: Request, session: Session = Depends(get_session)):
    with stage("assignment"):
        with session.begin():
            event = lock_event(session, event_id)
            with stage("judge_lookup"):
                judge = authenticated_judge(session, event_id, request)
            return assign_batch(session, event, judge)


def write_batch(event_id: UUID, batch_id: UUID, data: LiveProgress, session: Session, submit: bool,
                request: Request | None = None, organizer: OrganizerAccess | None = None,
                judge_id: UUID | None = None):
    with session.begin():
        # Drafts may release reservations but never claim new ones. FOR SHARE
        # lets unrelated drafts proceed while excluding assignment, submission,
        # abandonment and event closure. Always lock the event before the batch.
        event = lock_event(session, event_id, shared=not submit)
        judge = authenticated_judge(session, event_id, request) if organizer is None else event_record(
            session, Judge, event_id, judge_id
        )
        query = select(LiveBatch).where(LiveBatch.event_id == event_id, LiveBatch.id == batch_id)
        batch = session.scalar(query if submit else query.with_for_update())
        if batch is None:
            raise HTTPException(404, "Record not found in this event.")
        if batch.judge_id != judge.id:
            raise HTTPException(404, "Batch not found for this judge.")
        if submit and batch.state == "submitted":
            # A lost response can cause a legitimate retry. A different ballot
            # from a second device must never look like a successful submission.
            saved = ballot(batch)
            if (data.outcomes != saved["outcomes"] or data.ranking != saved["ranking"]
                    or (data.notes is not None and data.notes != saved["notes"])):
                raise HTTPException(409, "This batch was already submitted with different results.")
            view = current_judge_view(session, event, judge)
            if organizer is not None:
                return {"judge_name": judge.name, "attempt": load_batch_payload(session, event, judge, batch),
                        "status": view["status"]}
            return view
        if event.status != "live" or batch.state != "active":
            raise HTTPException(409, "This batch is closed for edits. Reload your judging status.")
        if data.version != batch.version:
            raise HTTPException(409, "The batch changed on another device. Reload your saved work.")
        validate_progress(data, batch, submit)
        # The event lock serializes both judge and organizer submissions.
        absent_ids = [v.team_id for v, outcome in zip(batch.visits, data.outcomes, strict=True)
                      if outcome == "absent"]
        prior_absences = set()
        if submit and absent_ids:
            prior_absences = set(session.scalars(
                select(LiveVisit.team_id).join(LiveBatch, LiveBatch.id == LiveVisit.batch_id)
                .where(LiveBatch.event_id == event_id, LiveBatch.state == "submitted",
                       LiveVisit.team_id.in_(absent_ids), LiveVisit.outcome == "absent")
            ))
        ranks = {position: rank for rank, position in enumerate(data.ranking, start=1)}
        for visit, outcome in zip(batch.visits, data.outcomes, strict=True):
            if visit.outcome is not None and visit.outcome != outcome:
                raise HTTPException(409, "Saved visit outcomes are final. Reload your saved work.")
            visit.outcome = outcome
            visit.rank = ranks.get(visit.position)
            visit.held = not submit and outcome != "evaluated"
            if submit and outcome == "absent" and visit.team_id not in prior_absences:
                visit.review_slot = None
        if data.notes is not None:
            batch.notes = data.notes
        if organizer is not None:
            batch.organizer_updated_by = organizer.account_id
        batch.version += 1
        if submit:
            batch.state = "submitted"
            batch.ended_at = datetime.now(timezone.utc)
        session.flush()
        if not submit:
            view = active_view(session, event, judge, batch)
            if organizer is not None:
                return {key: view[key] for key in ("judge_name", "attempt", "status")}
            return view
        state = JudgeAvailability(session, event, judge, status_only=True)
        status = state.judge_status(judge)
        if organizer is not None:
            return {"judge_name": judge.name, "attempt": load_batch_payload(session, event, judge, batch),
                    "status": status}
        return state.idle_view(judge, status)


@router.patch("/judge/batches/{batch_id}")
def save(event_id: UUID, batch_id: UUID, data: LiveProgress, request: Request, session: Session = Depends(get_session)):
    return write_batch(event_id, batch_id, data, session, submit=False, request=request)


@router.post("/judge/batches/{batch_id}/submit")
def submit(event_id: UUID, batch_id: UUID, data: LiveProgress, request: Request, session: Session = Depends(get_session)):
    return write_batch(event_id, batch_id, data, session, submit=True, request=request)


@organizer_router.get("/judges/{judge_id}/portal")
def organizer_judge_portal(event_id: UUID, judge_id: UUID, response: Response,
                           session: Session = Depends(get_session)):
    event = require_event(session, event_id)
    judge = event_record(session, Judge, event_id, judge_id)
    response.headers["Cache-Control"] = "no-store"
    return current_judge_view(session, event, judge)


@organizer_router.post("/judges/{judge_id}/batch")
def organizer_assign_batch(event_id: UUID, judge_id: UUID,
                           session: Session = Depends(get_session)):
    with stage("assignment"):
        with session.begin():
            event = lock_event(session, event_id)
            with stage("judge_lookup"):
                judge = event_record(session, Judge, event_id, judge_id)
            return assign_batch(session, event, judge)


@organizer_router.patch("/judges/{judge_id}/batches/{batch_id}")
def organizer_save_batch(event_id: UUID, judge_id: UUID, batch_id: UUID, data: LiveProgress,
                         access: OrganizerAccess = Depends(require_organizer),
                         session: Session = Depends(get_session)):
    return write_batch(event_id, batch_id, data, session, submit=False, organizer=access, judge_id=judge_id)


@organizer_router.post("/judges/{judge_id}/batches/{batch_id}/submit")
def organizer_submit_batch(event_id: UUID, judge_id: UUID, batch_id: UUID, data: LiveProgress,
                           access: OrganizerAccess = Depends(require_organizer),
                           session: Session = Depends(get_session)):
    return write_batch(event_id, batch_id, data, session, submit=True, organizer=access, judge_id=judge_id)
