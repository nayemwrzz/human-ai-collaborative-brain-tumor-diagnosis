import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now
from app.models.ai import AiRun
from app.models.case import Case
from app.models.lookup import AssignmentStatus, StudyArm
from app.models.user import User


class Assignment(TimestampMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        Index("ix_assignments_case_id", "case_id"),
        Index("ix_assignments_user_id", "user_id"),
        Index("ix_assignments_study_arm_id", "study_arm_id"),
        Index("ix_assignments_status_id", "status_id"),
        Index("ix_assignments_ai_run_id", "ai_run_id"),
        Index(
            "uq_assignments_active_user_case_study_arm",
            "user_id",
            "case_id",
            "study_arm_id",
            unique=True,
            postgresql_where=text("cancelled_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    study_arm_id: Mapped[int] = mapped_column(ForeignKey("study_arms.id"), nullable=False)
    status_id: Mapped[int] = mapped_column(ForeignKey("assignment_statuses.id"), nullable=False)
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"))
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    assignment_batch_code: Mapped[str | None] = mapped_column(String(128))
    case_order_index: Mapped[int | None] = mapped_column(Integer)
    blinded_to_ai: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    blinded_to_ground_truth: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    case: Mapped[Case] = relationship()
    user: Mapped[User] = relationship(foreign_keys=[user_id])
    assigner: Mapped[User | None] = relationship(foreign_keys=[assigned_by])
    study_arm: Mapped[StudyArm] = relationship()
    status: Mapped[AssignmentStatus] = relationship()
    ai_run: Mapped[AiRun | None] = relationship()
