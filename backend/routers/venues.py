from models.team import Team
from models.live import BatchCorrection, LiveBatch, LiveVisit
from models.judge import Judge
from models.practice import PracticeRound
from models.organizer import OrganizerEvent
from auth import OrganizerAccess, require_organizer
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database import get_session
from models.venue import Building, Event, Room, VenueTable
from schemas.venue import ArchiveSetting, BuildingResponse, EventResponse, EventSettings, NamedInput, RoomResponse, TableLocation, TableMove

router = APIRouter(prefix="/api/events", tags=["Event setup"])


def require_event(session: Session, event_id: UUID, *, editing=False, allow_live=False):
    event = session.get(Event, event_id, with_for_update=editing)
    if event is None:
        raise HTTPException(404, "Event not found")
    if event.archived:
        raise HTTPException(409, "Restore this event from Events first.")
    if editing and event.status != "setup" and not (allow_live and event.status == "live"):
        raise HTTPException(409, "Event setup is closed")
    return event


def check_table_moves(session: Session, event: Event, numbers: set[int]):
    if event.status != "live":
        return
    # Evaluated visits release their reservation before the batch is submitted.
    blocked = session.scalar(
        select(Team.table_number).join(LiveVisit, LiveVisit.team_id == Team.id)
        .join(LiveBatch, LiveBatch.id == LiveVisit.batch_id)
        .where(Team.event_id == event.id, Team.table_number.in_(numbers), LiveBatch.state == "active")
        .order_by(Team.table_number).limit(1)
    )
    if blocked is not None:
        raise HTTPException(409, f"Table {blocked} is in an active batch. Wait until the batch ends before moving it.")


@router.get("", response_model=list[EventResponse])
def list_events(session: Session = Depends(get_session), access: OrganizerAccess = Depends(require_organizer),
                include_archived: bool = False):
    statement = select(Event).where(Event.id.in_(access.events)).order_by(Event.name, Event.id)
    if not include_archived:
        statement = statement.where(~Event.archived)
    return session.scalars(statement).all()


def managed_event(session: Session, event_id: UUID, access: OrganizerAccess):
    event = session.get(Event, event_id, with_for_update=True)
    if event is None:
        raise HTTPException(404, "Event not found.")
    membership = session.get(OrganizerEvent, (access.account_id, event_id))
    if not membership or not membership.owns_event:
        raise HTTPException(403, "Only the event owner can manage this event.")
    if event.status == "live":
        raise HTTPException(409, "End live judging before archiving or deleting this event.")
    return event


@router.patch("/{event_id}/archive", response_model=EventResponse)
def archive_event(event_id: UUID, data: ArchiveSetting, session: Session = Depends(get_session),
                  access: OrganizerAccess = Depends(require_organizer)):
    with session.begin():
        event = managed_event(session, event_id, access)
        event.archived = data.archived
    return event


@router.delete("/{event_id}")
def delete_event(event_id: UUID, session: Session = Depends(get_session),
                 access: OrganizerAccess = Depends(require_organizer)):
    with session.begin():
        event = managed_event(session, event_id, access)
        batches = select(LiveBatch.id).where(LiveBatch.event_id == event_id)
        for model in (BatchCorrection, LiveVisit):
            session.execute(delete(model).where(model.batch_id.in_(batches)))
        # Practice attempts and sponsor entries cascade from judges and teams.
        for model in (LiveBatch, Judge, PracticeRound, Team, VenueTable, Room, Building):
            session.execute(delete(model).where(model.event_id == event_id))
        session.delete(event)
    return {"deleted": event_id}


@router.post("", status_code=201, response_model=EventResponse)
def create_event(data: NamedInput, session: Session = Depends(get_session),
                 access: OrganizerAccess = Depends(require_organizer)):
    with session.begin():
        event = Event(name=data.name)
        session.add(event)
        session.flush()
        session.add(OrganizerEvent(event_id=event.id, organizer_id=access.account_id, owns_event=True))
    return event


@router.patch("/{event_id}/settings", response_model=EventResponse)
def update_settings(event_id: UUID, data: EventSettings, session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        if data.target_reviews_per_team is not None:
            event.target_reviews_per_team = data.target_reviews_per_team
        if data.name is not None:
            event.name = data.name
        if data.max_batches_per_judge is not None:
            event.max_batches_per_judge = data.max_batches_per_judge
        if "main_tracks" in data.model_fields_set:
            event.main_tracks = list(dict.fromkeys(track.strip() for track in data.main_tracks))
        if "sponsor_tracks" in data.model_fields_set:
            event.sponsor_tracks = list(dict.fromkeys(track.strip() for track in data.sponsor_tracks))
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


@router.get("/{event_id}/tables", response_model=list[TableLocation])
def list_tables(event_id: UUID, session: Session = Depends(get_session)):
    require_event(session, event_id)
    return session.scalars(select(VenueTable).where(
        VenueTable.event_id == event_id
    ).order_by(VenueTable.table_number)).all()


@router.post("/{event_id}/rooms/{room_id}/tables")
def set_tables(event_id: UUID, room_id: UUID, numbers: list[int], session: Session = Depends(get_session)):
    requested = set(numbers)
    if len(requested) != len(numbers) or any(n < 1 or n > 2147483647 for n in numbers):
        raise HTTPException(422, "Use distinct positive table numbers.")
    with session.begin():
        require_event(session, event_id, editing=True)
        room = session.get(Room, room_id)
        if not room or room.event_id != event_id:
            raise HTTPException(404, "Room not found in this event")
        current = set()
        for table in list_tables(event_id, session):
            if table.room_id == room_id:
                current.add(table.table_number)
            elif table.table_number in requested:
                raise HTTPException(409, f"Table {table.table_number} is mapped to another room.")
        removed = current - requested
        if removed:
            occupied = session.scalar(select(Team.table_number).where(
                Team.event_id == event_id, Team.table_number.in_(removed)))
            if occupied:
                raise HTTPException(409, f"Table {occupied} already has a team and cannot be removed.")
            session.execute(delete(VenueTable).where(
                VenueTable.event_id == event_id, VenueTable.table_number.in_(removed)))
        session.add_all(VenueTable(event_id=event_id, room_id=room_id, table_number=n)
                        for n in requested - current)
    return {"count": len(requested)}


@router.post("/{event_id}/tables/move")
def move_tables(event_id: UUID, move: TableMove, session: Session = Depends(get_session)):
    numbers = set(move.tables)
    if not numbers or move.source_room == move.destination_room:
        raise HTTPException(422, "Choose tables and a different room.")
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        check_table_moves(session, event, numbers)
        destination = session.get(Room, move.destination_room)
        if not destination or destination.event_id != event_id:
            raise HTTPException(404, "Destination room not found in this event")
        moving = [t for t in list_tables(event_id, session)
                  if t.room_id == move.source_room and t.table_number in numbers]
        if len(moving) != len(numbers):
            raise HTTPException(409, "Table locations have changed. Refresh the map and try again.")
        for table in moving:
            table.room_id = move.destination_room
    return {"moved": len(moving)}


@router.delete("/{event_id}/rooms/{room_id}")
def delete_room(event_id: UUID, room_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        room = session.get(Room, room_id)
        if not room or room.event_id != event_id:
            raise HTTPException(404, "Room not found in this event")
        occupied = session.scalar(select(Team.id).join(Team.location).where(
            Team.event_id == event_id, VenueTable.room_id == room_id))
        if occupied:
            raise HTTPException(409, "Move all assigned tables out of this room before deleting it.")
        session.execute(delete(VenueTable).where(VenueTable.room_id == room_id))
        session.delete(room)
    return {"deleted": room_id}
