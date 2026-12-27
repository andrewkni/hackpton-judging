from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class Event(Base):
    __tablename__ = "events"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    name: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="setup")
    max_batches_per_judge: Mapped[int] = mapped_column(server_default="5")

    __table_args__ = (
        CheckConstraint("status IN ('setup', 'live', 'closed')"),
        CheckConstraint("max_batches_per_judge > 0"),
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
        UniqueConstraint("event_id", "building_id", "id"),
    )
