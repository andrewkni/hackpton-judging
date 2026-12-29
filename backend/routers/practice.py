from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import require_organizer
from database import get_session
from models.judge import Judge
from models.practice import PracticeAttempt, PracticeRound
from models.team import Team
from models.venue import Event, Room, VenueTable
from routers.venues import require_event
from routers.judge_access import judge_session

router = APIRouter(prefix="/api/events/{event_id}/practice", tags=["Practice"])
BATCH_SIZE = 5
# Previously issued batches may have a different size. Writes check the saved project count.
MAX_BATCH_SIZE = 20
SAMPLE_NAMES = ("Campus Compass", "Study Buddy", "Rain Check", "Food Loop", "Quiet Hours")


class RoundSetting(BaseModel):
    open: bool


class Progress(BaseModel):
    version: int = Field(ge=0)
    outcomes: list[Literal["evaluated", "absent"] | None] = Field(min_length=3, max_length=MAX_BATCH_SIZE)
    ranking: list[Annotated[int, Field(strict=True, ge=1, le=MAX_BATCH_SIZE)]] = Field(max_length=3)


def round_status(session: Session, event: Event):
    practice = session.get(PracticeRound, event.id)
    statuses = session.execute(
        select(Judge, PracticeAttempt.submitted_at, PracticeAttempt.judge_id)
        .outerjoin(PracticeAttempt, PracticeAttempt.judge_id == Judge.id)
        .where(Judge.event_id == event.id)
        .order_by(Judge.name, Judge.id)
    ).all()
    return {
        "open": bool(practice and practice.is_open and event.status == "setup"),
        "can_manage": event.status == "setup",
        "event_id": event.join_code,
        "judges": [
            {
                "id": judge.id, "name": judge.name, "email": judge.email,
                "building_id": judge.building_id, "checked_in": judge.checked_in,
                "progress": "submitted" if submitted else "in_progress" if attempt_id else "not_started",
            }
            for judge, submitted, attempt_id in statuses
        ],
    }


@router.get("/organizer", dependencies=[Depends(require_organizer)])
def organizer_status(event_id: UUID, session: Session = Depends(get_session)):
    return round_status(session, require_event(session, event_id))


@router.post("/organizer", dependencies=[Depends(require_organizer)])
def set_round(event_id: UUID, setting: RoundSetting, session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True)
        practice = session.get(PracticeRound, event_id)
        if practice is None:
            session.add(PracticeRound(event_id=event_id, is_open=setting.open))
        else:
            practice.is_open = setting.open
        session.flush()
        result = round_status(session, event)
    return result


def judge_context(session: Session, event_id: UUID, request: Request):
    event = session.get(Event, event_id, with_for_update=True)
    judge = judge_session(session, request, event_id, datetime.now(timezone.utc))
    if event is None or event.archived or judge is None:
        raise HTTPException(401, "Sign in with the event ID and your personal code.")
    practice = session.get(PracticeRound, event_id)
    is_open = bool(practice and practice.is_open and event.status == "setup" and judge.building_id)
    attempt = session.get(PracticeAttempt, judge.id)
    return event, judge, is_open, attempt


def snapshot(session: Session, judge: Judge):
    rows = session.execute(
        select(Team.project_name, Team.table_number, Room.name)
        .join(VenueTable, (VenueTable.event_id == Team.event_id) & (VenueTable.table_number == Team.table_number))
        .join(VenueTable.room)
        .where(Team.event_id == judge.event_id, Team.status == "active", Room.building_id == judge.building_id)
        .order_by(Team.table_number)
        .limit(BATCH_SIZE)
    ).all()
    projects = [{"name": name, "table": table, "room": room, "sample": False} for name, table, room in rows]
    for name in SAMPLE_NAMES[:BATCH_SIZE - len(projects)]:
        projects.append({"name": name, "table": None, "room": None, "sample": True})
    return projects


def attempt_view(event: Event, judge: Judge, is_open: bool, attempt: PracticeAttempt | None):
    batch = None
    if attempt is not None:
        batch = {
            "projects": attempt.projects, "outcomes": attempt.outcomes, "ranking": attempt.ranking,
            "version": attempt.version, "submitted_at": attempt.submitted_at,
        }
    return {"event_name": event.name, "judge_name": judge.name, "open": is_open, "event_status": event.status,
            "needs_building": judge.building_id is None, "attempt": batch}


@router.post("/attempt")
def open_attempt(event_id: UUID, request: Request, session: Session = Depends(get_session)):
    with session.begin():
        event, judge, is_open, attempt = judge_context(session, event_id, request)
        if is_open and attempt is None:
            attempt = PracticeAttempt(judge_id=judge.id, event_id=event_id, projects=snapshot(session, judge),
                                      outcomes=[None] * BATCH_SIZE, ranking=[])
            session.add(attempt)
            session.flush()
        result = attempt_view(event, judge, is_open, attempt)
    return result


def write_progress(event_id: UUID, data: Progress, request: Request, session: Session, submit: bool):
    with session.begin():
        event, judge, is_open, attempt = judge_context(session, event_id, request)
        if attempt is None:
            raise HTTPException(409, "Open the practice batch first.")
        if submit and attempt.submitted_at:
            return attempt_view(event, judge, is_open, attempt)
        if not is_open or attempt.submitted_at:
            raise HTTPException(409, "This batch is closed for edits.")
        if data.version != attempt.version:
            raise HTTPException(409, "Progress changed on another device. Reload the saved batch.")
        if len(data.outcomes) != len(attempt.projects):
            raise HTTPException(422, "Provide one outcome for each assigned project.")
        evaluated = {index for index, outcome in enumerate(data.outcomes, start=1) if outcome == "evaluated"}
        final_size = min(3, len(evaluated))
        if len(set(data.ranking)) != len(data.ranking) or set(data.ranking) - evaluated:
            raise HTTPException(422, "Rank distinct evaluated projects only.")
        if submit and (None in data.outcomes or len(data.ranking) != final_size):
            raise HTTPException(422, "Finish every visit and rank the required projects before submitting.")
        attempt.outcomes = data.outcomes
        attempt.ranking = data.ranking
        attempt.version += 1
        if submit:
            attempt.submitted_at = datetime.now(timezone.utc)
        result = attempt_view(event, judge, is_open, attempt)
    return result


@router.patch("/attempt")
def save_progress(event_id: UUID, data: Progress, request: Request,
                  session: Session = Depends(get_session)):
    return write_progress(event_id, data, request, session, submit=False)


@router.post("/submit")
def submit_attempt(event_id: UUID, data: Progress, request: Request,
                   session: Session = Depends(get_session)):
    return write_progress(event_id, data, request, session, submit=True)


@router.post("/complete")
def complete_attempt(event_id: UUID, request: Request, session: Session = Depends(get_session)):
    """Record completion without persisting the practice scores or notes."""
    with session.begin():
        event, judge, is_open, attempt = judge_context(session, event_id, request)
        if attempt is None:
            raise HTTPException(409, "Open the practice batch first.")
        if attempt.submitted_at is None:
            if not is_open:
                raise HTTPException(409, "This practice round is closed.")
            attempt.submitted_at = datetime.now(timezone.utc)
        result = attempt_view(event, judge, is_open, attempt)
    return result
