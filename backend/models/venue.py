from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models import Base


class Event(Base):
    __tablename__ = "events"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    name: Mapped[str]
    join_code: Mapped[str] = mapped_column(
        unique=True, server_default=text("upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 10))")
    )
    status: Mapped[str] = mapped_column(server_default="setup")
    archived: Mapped[bool] = mapped_column(server_default=text("false"))
    max_batches_per_judge: Mapped[int] = mapped_column(server_default="5")
    target_reviews_per_team: Mapped[int] = mapped_column(server_default="4")
    main_tracks: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    sponsor_tracks: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))

    __table_args__ = (
        CheckConstraint("status IN ('setup', 'live', 'closed')"),
        CheckConstraint("max_batches_per_judge > 0"),
        CheckConstraint("target_reviews_per_team > 0", name="review_target"),
    )


class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    name: Mapped[str]

    __table_args__ = (
        UniqueConstraint("event_id", "name"),
        UniqueConstraint("event_id", "id"),
    )


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID]
    building_id: Mapped[UUID]
    name: Mapped[str]

    __table_args__ = (
        ForeignKeyConstraint(["event_id", "building_id"], ["buildings.event_id", "buildings.id"]),
        UniqueConstraint("building_id", "name"),
        UniqueConstraint("event_id", "id", name="uq_room_event"),
        UniqueConstraint("event_id", "building_id", "id"),
    )


class VenueTable(Base):
    __tablename__ = "venue_tables"

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    table_number: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[UUID]
    __table_args__ = (
        CheckConstraint("table_number > 0"),
        ForeignKeyConstraint(["event_id", "room_id"], ["rooms.event_id", "rooms.id"]),
        UniqueConstraint("event_id", "table_number", "room_id"),
    )
    room: Mapped[Room] = relationship(lazy="joined")
