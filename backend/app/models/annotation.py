import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now
from app.models.assignment import Assignment
from app.models.case import Case
from app.models.lookup import ModalityType
from app.models.user import User


class AnnotationSession(Base):
    __tablename__ = "annotation_sessions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "session_number", name="uq_annotation_sessions_assignment_session_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    session_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(64), default="ACTIVE", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_elapsed_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    total_active_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    total_idle_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    idle_threshold_seconds: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    browser_name: Mapped[str | None] = mapped_column(String(128))
    os_name: Mapped[str | None] = mapped_column(String(128))
    device_type: Mapped[str | None] = mapped_column(String(128))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    assignment: Mapped[Assignment] = relationship()
    case: Mapped[Case] = relationship()
    user: Mapped[User] = relationship()


class InteractionEvent(Base):
    __tablename__ = "interaction_events"
    __table_args__ = (
        Index("ix_interaction_events_session_id", "session_id"),
        Index("ix_interaction_events_assignment_id", "assignment_id"),
        Index("ix_interaction_events_case_id", "case_id"),
        Index("ix_interaction_events_user_id", "user_id"),
        Index("ix_interaction_events_event_type", "event_type"),
        Index("ix_interaction_events_event_timestamp", "event_timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("annotation_sessions.id"), nullable=False)
    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(128))
    modality_type_id: Mapped[int | None] = mapped_column(ForeignKey("modality_types.id"))
    orientation: Mapped[str | None] = mapped_column(String(64))
    slice_index: Mapped[int | None] = mapped_column(Integer)
    brush_size: Mapped[Decimal | None] = mapped_column(Numeric)
    label_value: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    session: Mapped[AnnotationSession] = relationship()
    modality_type: Mapped[ModalityType | None] = relationship()
