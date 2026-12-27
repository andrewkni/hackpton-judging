from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class Judge(Base):
    __tablename__ = "judges"
    __table_args__ = (
        UniqueConstraint("event_id", "email"),
        ForeignKeyConstraint(["event_id", "building_id"], ["buildings.event_id", "buildings.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    name: Mapped[str]
    email: Mapped[str | None]
    building_id: Mapped[UUID | None]
    checked_in: Mapped[bool] = mapped_column(server_default=false())
