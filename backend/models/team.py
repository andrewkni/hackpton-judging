from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID]
    building_id: Mapped[UUID]
    room_id: Mapped[UUID]
    team_number: Mapped[int]
    project_name: Mapped[str]
    table_number: Mapped[int]
    description: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="active")

    __table_args__ = (
        ForeignKeyConstraint(
            ["event_id", "building_id", "room_id"],
            ["rooms.event_id", "rooms.building_id", "rooms.id"],
        ),
        UniqueConstraint("event_id", "team_number"),
        UniqueConstraint("event_id", "table_number"),
        CheckConstraint("team_number > 0 AND table_number > 0"),
        CheckConstraint("status IN ('active', 'paused', 'withdrawn')"),
    )
