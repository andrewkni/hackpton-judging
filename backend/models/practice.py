from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class PracticeRound(Base):
    __tablename__ = "practice_rounds"

    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"), primary_key=True)
    is_open: Mapped[bool] = mapped_column(server_default=false())


class PracticeAttempt(Base):
    __tablename__ = "practice_attempts"

    judge_id: Mapped[UUID] = mapped_column(ForeignKey("judges.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("practice_rounds.event_id"), index=True)
    projects: Mapped[list[dict]] = mapped_column(JSONB)
    outcomes: Mapped[list] = mapped_column(JSONB)
    ranking: Mapped[list[int]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=0)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
