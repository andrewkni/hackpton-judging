from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, UniqueConstraint, false, func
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
    paused: Mapped[bool] = mapped_column(server_default=false())
    code_digest: Mapped[str | None] = mapped_column(unique=True)
    encrypted_code: Mapped[str | None]
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_digest: Mapped[str | None] = mapped_column(unique=True)
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JudgeLoginLimit(Base):
    __tablename__ = "judge_login_limits"

    key: Mapped[str] = mapped_column(primary_key=True)
    count: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
