from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Text, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models import Base
from models.venue import VenueTable


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id", name="fk_team_event"))
    team_number: Mapped[int]
    location: Mapped[VenueTable | None] = relationship(lazy="joined")

    @property
    def room_id(self):
        return self.location.room_id if self.location else None

    @property
    def building_id(self):
        return self.location.room.building_id if self.location else None

    project_name: Mapped[str]
    table_number: Mapped[int | None]
    table_override: Mapped[bool] = mapped_column(server_default="false")
    description: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="active")

    __table_args__ = (
        UniqueConstraint("event_id", "team_number", name="uq_event_team_number"),
        CheckConstraint("team_number > 0", name="positive_team_number"),
        CheckConstraint("NOT table_override OR table_number IS NOT NULL", name="override_has_table"),
        ForeignKeyConstraint(["event_id", "table_number"],
                             ["venue_tables.event_id", "venue_tables.table_number"], name="fk_team_table"),
        UniqueConstraint("event_id", "devpost_url", name="uq_event_submission"),
        CheckConstraint("devpost_url IS NULL OR (main_track IS NOT NULL AND trim(main_track) <> '')", name="submission_track"),
        UniqueConstraint("event_id", "table_number"),
        CheckConstraint("table_number > 0"),
        CheckConstraint("status IN ('active', 'paused', 'withdrawn')"),
    )

    devpost_url: Mapped[str | None] = mapped_column(Text)
    main_track: Mapped[str | None] = mapped_column(Text)
    entries: Mapped[list["SponsorEntry"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="SponsorEntry.track"
    )

    @property
    def sponsors(self):
        return [entry.track for entry in self.entries]


class SponsorEntry(Base):
    __tablename__ = "team_sponsors"

    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    track: Mapped[str] = mapped_column(Text, primary_key=True)
