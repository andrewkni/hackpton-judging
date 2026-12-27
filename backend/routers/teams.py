from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_session
from models.team import Team
from models.venue import Room
from routers.venues import require_event
from schemas.team import TeamCreate, TeamResponse

router = APIRouter(prefix="/api/events/{event_id}/teams", tags=["Teams"])


@router.get("", response_model=list[TeamResponse])
def get_teams(event_id: UUID, session: Session = Depends(get_session)):
    require_event(session, event_id)
    statement = select(Team).where(Team.event_id == event_id).order_by(Team.team_number)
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
        require_event(session, event_id, editing=True)
        room = session.get(Room, data.room_id)
        if room is None or room.event_id != event_id:
            raise HTTPException(404, "Room not found in this event")

        if session.scalar(select(Team.id).where(
            Team.event_id == event_id, Team.team_number == data.team_number
        )):
            raise HTTPException(409, "Team number already used in this event")
        if session.scalar(select(Team.id).where(
            Team.event_id == event_id, Team.table_number == data.table_number
        )):
            raise HTTPException(409, "Table occupied in this event")

        team = Team(event_id=event_id, building_id=room.building_id, **data.model_dump())
        session.add(team)
    return team
