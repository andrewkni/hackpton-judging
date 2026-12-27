from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database import get_session
from models.venue import Building, Event, Room
from schemas.venue import BuildingResponse, EventResponse, NamedInput, RoomResponse

router = APIRouter(prefix="/api/events", tags=["Event setup"])


def require_event(session: Session, event_id: UUID, *, editing=False):
    event = session.get(Event, event_id, with_for_update=editing)
    if event is None:
        raise HTTPException(404, "Event not found")
    if editing and event.status != "setup":
        raise HTTPException(409, "Event setup is closed")
    return event


@router.get("", response_model=list[EventResponse])
def list_events(session: Session = Depends(get_session)):
    return session.scalars(select(Event).order_by(Event.name)).all()


@router.post("", status_code=201, response_model=EventResponse)
def create_event(data: NamedInput, session: Session = Depends(get_session)):
    with session.begin():
        event = Event(name=data.name)
        session.add(event)
    return event


@router.get("/{event_id}/buildings", response_model=list[BuildingResponse])
def list_buildings(event_id: UUID, session: Session = Depends(get_session)):
    require_event(session, event_id)
    return session.scalars(select(Building).where(Building.event_id == event_id).order_by(Building.name)).all()


@router.post("/{event_id}/buildings", status_code=201, response_model=BuildingResponse)
def add_building(event_id: UUID, data: NamedInput, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        building = session.scalar(
            insert(Building).values(event_id=event_id, name=data.name)
            .on_conflict_do_nothing(index_elements=[Building.event_id, Building.name])
            .returning(Building)
        )
        if building is None:
            raise HTTPException(409, "Building name already used in this event")
    return building


@router.get("/{event_id}/rooms", response_model=list[RoomResponse])
def list_rooms(event_id: UUID, session: Session = Depends(get_session)):
    require_event(session, event_id)
    return session.scalars(select(Room).where(Room.event_id == event_id).order_by(Room.name)).all()


@router.post("/{event_id}/buildings/{building_id}/rooms", status_code=201, response_model=RoomResponse)
def add_room(event_id: UUID, building_id: UUID, data: NamedInput, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        building = session.get(Building, building_id)
        if building is None or building.event_id != event_id:
            raise HTTPException(404, "Building not found in this event")
        room = session.scalar(
            insert(Room).values(event_id=event_id, building_id=building_id, name=data.name)
            .on_conflict_do_nothing(index_elements=[Room.building_id, Room.name])
            .returning(Room)
        )
        if room is None:
            raise HTTPException(409, "Room name already used in this building")
    return room
