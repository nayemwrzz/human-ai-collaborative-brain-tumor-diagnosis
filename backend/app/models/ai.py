import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now
from app.models.case import Case
from app.models.lookup import TumorType, WhoGrade
from app.models.storage import StorageObject
from app.models.user import User


class AiModel(Base):
    __tablename__ = "ai_models"
    __table_args__ = (UniqueConstraint("model_name", "model_version", "task_type", name="uq_ai_models_name_version_task"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    architecture: Mapped[str | None] = mapped_column(String(255))
    framework: Mapped[str | None] = mapped_column(String(128))
    training_dataset: Mapped[str | None] = mapped_column(String(255))
    input_modalities_json: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    config_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    metrics_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AiRun(Base):
    __tablename__ = "ai_runs"
    __table_args__ = (
        Index("ix_ai_runs_case_id", "case_id"),
        Index("ix_ai_runs_status", "status"),
        Index("ix_ai_runs_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    segmentation_model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_models.id"))
    classification_model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_models.id"))
    grading_model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_models.id"))
    status: Mapped[str] = mapped_column(String(64), default="PENDING", nullable=False)
    request_payload_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    response_payload_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_processing_time_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    case: Mapped[Case] = relationship()
    requester: Mapped[User | None] = relationship()


class AiSegmentationOutput(Base):
    __tablename__ = "ai_segmentation_outputs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ai_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    storage_object_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("storage_objects.id"),
        nullable=False,
    )
    label_schema_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    tumor_volume_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class AiDiagnosticOutput(Base):
    __tablename__ = "ai_diagnostic_outputs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ai_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    predicted_tumor_type_id: Mapped[int | None] = mapped_column(ForeignKey("tumor_types.id"))
    tumor_type_confidence: Mapped[Decimal | None] = mapped_column(Numeric)
    tumor_type_probabilities_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    predicted_grade_id: Mapped[int | None] = mapped_column(ForeignKey("who_grades.id"))
    grade_confidence: Mapped[Decimal | None] = mapped_column(Numeric)
    grade_probabilities_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    raw_output_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    predicted_tumor_type: Mapped[TumorType | None] = relationship(foreign_keys=[predicted_tumor_type_id])
    predicted_grade: Mapped[WhoGrade | None] = relationship(foreign_keys=[predicted_grade_id])
