from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class Organizer(Base):
    __tablename__ = "organizers"
    __table_args__ = (UniqueConstraint("username", name="uq_organizers_username"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    email: Mapped[str] = mapped_column(unique=True)
    username: Mapped[str | None]
    password_hash: Mapped[str | None]
    is_owner: Mapped[bool] = mapped_column(server_default=false())
    failed_logins: Mapped[int] = mapped_column(server_default="0")
    retry_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrganizerEvent(Base):
    __tablename__ = "organizer_events"

    organizer_id: Mapped[UUID] = mapped_column(ForeignKey("organizers.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True, index=True)
    owns_event: Mapped[bool] = mapped_column(server_default=false())


class OrganizerSession(Base):
    __tablename__ = "organizer_sessions"

    digest: Mapped[str] = mapped_column(primary_key=True)
    organizer_id: Mapped[UUID] = mapped_column(ForeignKey("organizers.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
