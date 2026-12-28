from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models import Base


class LiveBatch(Base):
    __tablename__ = "live_batches"
    __table_args__ = (
        CheckConstraint("state IN ('active', 'submitted', 'abandoned')", name="live_batch_state"),
        Index("ix_live_batches_event_id", "event_id"),
        Index("uq_live_active_judge", "judge_id", unique=True, postgresql_where=text("state = 'active'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    judge_id: Mapped[UUID] = mapped_column(ForeignKey("judges.id"))
    state: Mapped[str] = mapped_column(server_default="active")
    version: Mapped[int] = mapped_column(server_default="0")
    notes: Mapped[str] = mapped_column(Text, server_default="")
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    abandoned_by: Mapped[UUID | None] = mapped_column(ForeignKey("organizers.id"))
    organizer_updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("organizers.id"))
    visits: Mapped[list["LiveVisit"]] = relationship(order_by="LiveVisit.position", lazy="selectin")


class LiveVisit(Base):
    __tablename__ = "live_visits"
    __table_args__ = (
        UniqueConstraint("batch_id", "position", name="uq_live_visit_position"),
        UniqueConstraint("team_id", "review_slot", name="uq_live_team_review_slot"),
        Index("uq_live_team_reservation", "team_id", unique=True, postgresql_where=text("held")),
        CheckConstraint("position BETWEEN 1 AND 5", name="live_visit_position"),
        CheckConstraint("review_slot BETWEEN 1 AND 3", name="live_review_slot"),
        CheckConstraint("NOT held OR review_slot IS NOT NULL", name="live_hold_has_slot"),
        CheckConstraint("outcome IN ('evaluated', 'absent')", name="live_visit_outcome"),
        CheckConstraint("rank IS NULL OR (rank BETWEEN 1 AND 3 AND outcome IS NOT NULL AND outcome = 'evaluated')",
                        name="live_visit_rank"),
        UniqueConstraint("batch_id", "rank", name="uq_live_batch_rank", deferrable=True, initially="DEFERRED"),
    )

    batch_id: Mapped[UUID] = mapped_column(ForeignKey("live_batches.id"), primary_key=True)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    position: Mapped[int]
    outcome: Mapped[str | None]
    rank: Mapped[int | None]
    held: Mapped[bool]
    review_slot: Mapped[int | None]


class BatchCorrection(Base):
    __tablename__ = "batch_corrections"

    batch_id: Mapped[UUID] = mapped_column(ForeignKey("live_batches.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    organizer_id: Mapped[UUID] = mapped_column(ForeignKey("organizers.id"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reason: Mapped[str] = mapped_column(Text)
    before: Mapped[dict] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB)
