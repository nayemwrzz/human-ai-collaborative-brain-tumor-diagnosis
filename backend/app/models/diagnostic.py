import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now
from app.models.ai import AiRun
from app.models.assignment import Assignment
from app.models.case import Case
from app.models.lookup import TumorType, WhoGrade
from app.models.user import User


class DiagnosticReview(TimestampMixin, Base):
    __tablename__ = "diagnostic_reviews"
    __table_args__ = (
        Index(
            "uq_diagnostic_reviews_one_final_per_assignment",
            "assignment_id",
            unique=True,
            postgresql_where=text("is_final IS TRUE"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"))
    ai_predicted_tumor_type_id: Mapped[int | None] = mapped_column(ForeignKey("tumor_types.id"))
    ai_tumor_type_confidence: Mapped[Decimal | None] = mapped_column(Numeric)
    ai_predicted_grade_id: Mapped[int | None] = mapped_column(ForeignKey("who_grades.id"))
    ai_grade_confidence: Mapped[Decimal | None] = mapped_column(Numeric)
    expert_final_tumor_type_id: Mapped[int] = mapped_column(ForeignKey("tumor_types.id"), nullable=False)
    expert_final_grade_id: Mapped[int] = mapped_column(ForeignKey("who_grades.id"), nullable=False)
    expert_agreed_with_ai_classification: Mapped[bool | None] = mapped_column(Boolean)
    expert_agreed_with_ai_grade: Mapped[bool | None] = mapped_column(Boolean)
    classification_review_time_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    grading_review_time_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    confidence_by_expert: Mapped[Decimal | None] = mapped_column(Numeric)
    notes: Mapped[str | None] = mapped_column(Text)
    is_final: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    assignment: Mapped[Assignment] = relationship()
    case: Mapped[Case] = relationship()
    user: Mapped[User] = relationship()
    ai_run: Mapped[AiRun | None] = relationship()
    expert_final_tumor_type: Mapped[TumorType] = relationship(foreign_keys=[expert_final_tumor_type_id])
    expert_final_grade: Mapped[WhoGrade] = relationship(foreign_keys=[expert_final_grade_id])
