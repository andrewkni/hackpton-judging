from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func, update
from pydantic import BaseModel, PositiveInt
from sqlalchemy.orm import Session

from database import get_session
from models.team import Team
from models.venue import Room, VenueTable
from routers.venues import check_table_moves, require_event
from schemas.team import TeamCreate, TeamResponse

router = APIRouter(prefix="/api/events/{event_id}/teams", tags=["Teams"])


@router.get("", response_model=list[TeamResponse])
def get_teams(event_id: UUID, session: Session = Depends(get_session)):
    require_event(session, event_id)
    statement = select(Team).where(Team.event_id == event_id).order_by(Team.table_number, Team.team_number)
    return session.scalars(statement).all()


@router.get("/{team_id}", response_model=TeamResponse)
def get_team(event_id: UUID, team_id: UUID, session: Session = Depends(get_session)):
    team = session.get(Team, team_id)
    if team is None or team.event_id != event_id:
        raise HTTPException(404, "Team not found in this event")
    return team


@router.post("", status_code=201, response_model=TeamResponse)
def create_team(event_id: UUID, data: TeamCreate, session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        if event.status == "live":
            tracks = session.scalars(select(Team.main_track).where(Team.event_id == event_id).distinct())
            if not data.main_track or data.main_track not in {t.strip() for t in tracks if t and t.strip()}:
                raise HTTPException(422, "Select an existing main track for this event.")
        elif data.main_track is not None:
            raise HTTPException(422, "Manual track selection is only available during live judging.")
        room = session.get(Room, data.room_id)
        if room is None or room.event_id != event_id:
            raise HTTPException(404, "Room not found in this event")

        if session.scalar(select(Team.id).where(
            Team.event_id == event_id, Team.table_number == data.table_number
        )):
            raise HTTPException(409, "Table occupied in this event")

        location = session.get(VenueTable, (event_id, data.table_number))
        if not location or location.room_id != room.id:
            raise HTTPException(409, "Table is not mapped to this room")

        last = session.scalar(select(func.max(Team.team_number)).where(Team.event_id == event_id))
        team = Team(event_id=event_id, team_number=(last or 0) + 1, **data.model_dump(exclude={"room_id"}))
        session.add(team)
    return team


class TablePlan(BaseModel):
    overrides: dict[UUID, PositiveInt]
    confirm: dict[UUID, PositiveInt] | None = None


@router.post("/assign-tables")
def assign_tables(event_id: UUID, plan: TablePlan | None = None, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        teams = session.scalars(select(Team).where(Team.event_id == event_id)
                                .order_by(Team.devpost_url, Team.team_number)).all()
        if any(t.table_number is not None for t in teams):
            raise HTTPException(409, "Delete table assignments first")
        numbers = session.scalars(select(VenueTable.table_number)
                                  .where(VenueTable.event_id == event_id)
                                  .order_by(VenueTable.table_number)).all()
        if len(numbers) < len(teams):
            raise HTTPException(409, f"Map {len(teams) - len(numbers)} more tables before assigning.")
        overrides = plan.overrides if plan else {}
        free = set(numbers)
        if overrides.keys() - {team.id for team in teams}:
            raise HTTPException(409, "Roster changed. Refresh before assigning.")
        for number in overrides.values():
            if number not in free:
                raise HTTPException(409, f"Table {number} is unmapped or requested twice.")
            free.remove(number)
        remaining = iter(sorted(free))
        proposed = {t.id: overrides[t.id] if t.id in overrides else next(remaining) for t in teams}
        if plan is not None:
            if plan.confirm is None:
                return proposed
            if plan.confirm != proposed:
                raise HTTPException(409, "Roster or tables changed. Preview again before saving.")
        for team in teams:
            team.table_number = proposed[team.id]
            team.table_override = team.id in overrides
    return {"assigned": len(teams)}


class TableEdit(BaseModel):
    previous: PositiveInt | None
    number: PositiveInt | None


@router.post("/table-assignments")
def save_tables(event_id: UUID, edits: dict[UUID, TableEdit], session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        teams = session.scalars(select(Team).where(Team.event_id == event_id)).all()
        roster = {t.id: t for t in teams}
        mapped = set(session.scalars(select(VenueTable.table_number).where(VenueTable.event_id == event_id)))
        occupied = {t.table_number for t in teams if t.id not in edits}
        for key, edit in edits.items():
            if key not in roster or roster[key].table_number != edit.previous:
                raise HTTPException(409, "Assignments changed. Reload before editing.")
            if edit.number is None:
                if event.status == "live":
                    raise HTTPException(409, "Teams must keep an assigned table during live judging.")
                continue
            if edit.number not in mapped:
                raise HTTPException(409, f"Table {edit.number} is not on the venue map.")
            if edit.number in occupied:
                raise HTTPException(409, f"Table {edit.number} is assigned more than once.")
            occupied.add(edit.number)

        check_table_moves(session, event, {edit.previous for edit in edits.values() if edit.previous is not None})
        # Release only the edited cells before applying swaps in the same transaction.
        for key in edits:
            roster[key].table_number = None
            roster[key].table_override = False
        session.flush()
        for key, edit in edits.items():
            roster[key].table_number = edit.number
    return {"updated": len(edits)}


@router.delete("/table-assignments")
def clear_tables(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        result = session.execute(
            update(Team)
            .where(Team.event_id == event_id, Team.table_number.is_not(None))
            .values(table_number=None, table_override=False)
        )
    return {"cleared": result.rowcount}


@router.delete("/{team_id}")
def delete_team(event_id: UUID, team_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        team = session.scalar(select(Team).where(Team.id == team_id, Team.event_id == event_id))
        if team is None:
            raise HTTPException(404, "Team not found in this event")
        session.delete(team)
    return {"deleted": True}
