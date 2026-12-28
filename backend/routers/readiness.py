"""Report the selected event's readiness for standard live judging batches."""

from collections import Counter
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import require_organizer
from database import get_session
from models.judge import Judge
from models.practice import PracticeAttempt, PracticeRound
from models.team import Team
from models.venue import Building, Event, Room, VenueTable
from routers.practice import BATCH_SIZE
from routers.judge_access import code_cipher, has_usable_code
from routers.venues import require_event

router = APIRouter(prefix="/api/events/{event_id}", dependencies=[Depends(require_organizer)],
                   tags=["Judging readiness"])


class Issue(BaseModel):
    code: str
    section: Literal["venues", "judges", "teams", "practice"]
    message: str
    building_id: UUID | None = None


class BuildingReadiness(BaseModel):
    id: UUID
    name: str
    active_teams: int
    checked_in_judges: int
    available_review_slots: int
    required_reviews: int


class Readiness(BaseModel):
    event_status: Literal["setup", "live", "closed"]
    ready: bool
    mapped_tables: int
    active_teams: int
    placed_teams: int
    checked_in_judges: int
    staffed_judges: int
    assigned_judges: int
    judges_with_usable_codes: int
    practice_open: bool
    practice_submissions: int
    buildings: list[BuildingReadiness]
    blockers: list[Issue]
    warnings: list[Issue]


def building_issues(event: Event, building: BuildingReadiness, blockers: list[Issue], warnings: list[Issue]):
    if not building.active_teams:
        return
    if not building.checked_in_judges:
        blockers.append(Issue(code="building_unstaffed", section="judges", building_id=building.id,
                              message=f"{building.name} needs a checked-in judge assigned to it."))
    if building.active_teams < BATCH_SIZE:
        blockers.append(Issue(
            code="building_short_batch", section="teams", building_id=building.id,
            message=f"{building.name} has {building.active_teams} of the {BATCH_SIZE} active teams "
                    "needed for a standard batch.",
        ))
    remainder = building.required_reviews % BATCH_SIZE
    if building.active_teams >= BATCH_SIZE and remainder:
        warnings.append(Issue(
            code="building_partial_batch", section="teams", building_id=building.id,
            message=f"{building.name} needs {building.required_reviews} reviews. With full attendance, "
                    f"batches of {BATCH_SIZE} leave at least {remainder} reviews unassigned. "
                    "Plan a manual review of incomplete teams before choosing finalists.",
        ))
    if 0 < building.checked_in_judges < event.target_reviews_per_team:
        warnings.append(Issue(
            code="building_few_judges", section="judges", building_id=building.id,
            message=f"{building.name} needs at least {event.target_reviews_per_team} different judges to meet the review target.",
        ))
    if 0 < building.available_review_slots < building.required_reviews:
        warnings.append(Issue(
            code="building_low_capacity", section="judges", building_id=building.id,
            message=f"{building.name} has an estimated {building.available_review_slots} review slots "
                    f"for {building.required_reviews} needed reviews.",
        ))


@router.get("/readiness", response_model=Readiness)
def get_readiness(event_id: UUID, response: Response, session: Session = Depends(get_session)):
    event = require_event(session, event_id)
    response.headers["Cache-Control"] = "no-store"
    return readiness_report(session, event)


def readiness_report(session: Session, event: Event):
    mapped_tables = session.scalar(select(func.count()).select_from(VenueTable)
                                   .where(VenueTable.event_id == event.id))
    team_counts = dict(session.execute(
        select(Room.building_id, func.count())
        .select_from(Team).outerjoin(Team.location).outerjoin(VenueTable.room)
        .where(Team.event_id == event.id, Team.status == "active")
        .group_by(Room.building_id)
    ).all())
    teams_without_tables = team_counts.pop(None, 0)
    placed_teams = sum(team_counts.values())
    active_teams = placed_teams + teams_without_tables

    judges = session.scalars(select(Judge).where(Judge.event_id == event.id)).all()
    checked_in = [judge for judge in judges if judge.checked_in]
    assigned = [judge for judge in judges if judge.building_id is not None]
    staffing = Counter(judge.building_id for judge in checked_in if judge.building_id is not None and not judge.paused)
    staffed_judges = sum(staffing.values())
    judges_with_usable_codes = 0
    cipher = code_cipher()
    if cipher is not None:
        now = datetime.now(timezone.utc)
        for judge in assigned:
            if has_usable_code(judge, cipher, now):
                judges_with_usable_codes += 1

    practice = session.get(PracticeRound, event.id)
    practice_open = bool(practice and practice.is_open)
    practice_submissions = session.scalar(
        select(func.count()).select_from(PracticeAttempt)
        .where(PracticeAttempt.event_id == event.id, PracticeAttempt.submitted_at.is_not(None))
    )

    buildings = [
        BuildingReadiness(
            id=building.id, name=building.name, active_teams=team_counts.get(building.id, 0),
            checked_in_judges=staffing[building.id],
            available_review_slots=staffing[building.id] * event.max_batches_per_judge * BATCH_SIZE,
            required_reviews=team_counts.get(building.id, 0) * event.target_reviews_per_team,
        )
        for building in session.scalars(select(Building).where(Building.event_id == event.id)
                                        .order_by(Building.name, Building.id))
    ]

    blockers = []
    warnings = []
    if event.status == "setup":
        if not mapped_tables:
            blockers.append(Issue(code="no_tables", section="venues", message="Map tables for the event."))
        if not active_teams:
            blockers.append(Issue(code="no_active_teams", section="teams", message="Add at least one active team."))
        if teams_without_tables:
            blockers.append(Issue(code="teams_without_tables", section="teams",
                                  message=f"Assign tables to all active teams ({teams_without_tables} remaining)."))
        if not checked_in:
            blockers.append(Issue(code="no_checked_in_judges", section="judges", message="Check in at least one judge."))
        judges_without_buildings = sum(judge.building_id is None for judge in checked_in)
        if judges_without_buildings:
            blockers.append(Issue(code="checked_in_without_buildings", section="judges",
                                  message=f"Assign buildings to all checked-in judges ({judges_without_buildings} remaining)."))
        judges_without_codes = len(assigned) - judges_with_usable_codes
        if judges_without_codes:
            blockers.append(Issue(
                code="assigned_without_codes", section="judges",
                message=f"Issue or replace personal codes for assigned judges ({judges_without_codes} remaining).",
            ))
        if practice_open:
            blockers.append(Issue(code="practice_open", section="practice",
                                  message="Close the practice round before live judging."))
        for building in buildings:
            building_issues(event, building, blockers, warnings)

    return Readiness(
        event_status=event.status, ready=event.status == "setup" and not blockers,
        mapped_tables=mapped_tables, active_teams=active_teams, placed_teams=placed_teams,
        checked_in_judges=len(checked_in), staffed_judges=staffed_judges, assigned_judges=len(assigned),
        judges_with_usable_codes=judges_with_usable_codes, practice_open=practice_open,
        practice_submissions=practice_submissions, buildings=buildings, blockers=blockers, warnings=warnings,
    )
