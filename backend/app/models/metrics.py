import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, BigInteger, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now


class SegmentationMetric(Base):
    __tablename__ = "segmentation_metrics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    study_arm_id: Mapped[int | None] = mapped_column(ForeignKey("study_arms.id"))
    predicted_segmentation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("segmentation_versions.id"),
        nullable=False,
    )
    reference_segmentation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("segmentation_versions.id"),
        nullable=False,
    )
    label_value: Mapped[int | None] = mapped_column(Integer)
    label_name: Mapped[str | None] = mapped_column(String(128))
    dice_score: Mapped[Decimal | None] = mapped_column(Numeric)
    iou_score: Mapped[Decimal | None] = mapped_column(Numeric)
    hausdorff_95_mm: Mapped[Decimal | None] = mapped_column(Numeric)
    assd_mm: Mapped[Decimal | None] = mapped_column(Numeric)
    sensitivity: Mapped[Decimal | None] = mapped_column(Numeric)
    specificity: Mapped[Decimal | None] = mapped_column(Numeric)
    precision_score: Mapped[Decimal | None] = mapped_column(Numeric)
    recall_score: Mapped[Decimal | None] = mapped_column(Numeric)
    f1_score: Mapped[Decimal | None] = mapped_column(Numeric)
    volume_predicted_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    volume_reference_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    volume_difference_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    volume_difference_percent: Mapped[Decimal | None] = mapped_column(Numeric)
    false_positive_voxels: Mapped[int | None] = mapped_column(BigInteger)
    false_negative_voxels: Mapped[int | None] = mapped_column(BigInteger)
    true_positive_voxels: Mapped[int | None] = mapped_column(BigInteger)
    true_negative_voxels: Mapped[int | None] = mapped_column(BigInteger)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    calculation_version: Mapped[str | None] = mapped_column(String(64))
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class DiagnosticMetric(Base):
    __tablename__ = "diagnostic_metrics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    study_arm_id: Mapped[int | None] = mapped_column(ForeignKey("study_arms.id"))
    diagnostic_review_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("diagnostic_reviews.id"),
    )
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"))
    predicted_tumor_type_id: Mapped[int | None] = mapped_column(ForeignKey("tumor_types.id"))
    reference_tumor_type_id: Mapped[int | None] = mapped_column(ForeignKey("tumor_types.id"))
    classification_correct: Mapped[bool | None] = mapped_column(Boolean)
    predicted_grade_id: Mapped[int | None] = mapped_column(ForeignKey("who_grades.id"))
    reference_grade_id: Mapped[int | None] = mapped_column(ForeignKey("who_grades.id"))
    grading_correct: Mapped[bool | None] = mapped_column(Boolean)
    grade_absolute_error: Mapped[int | None] = mapped_column(Integer)
    ai_human_classification_agreement: Mapped[bool | None] = mapped_column(Boolean)
    ai_human_grade_agreement: Mapped[bool | None] = mapped_column(Boolean)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    calculation_version: Mapped[str | None] = mapped_column(String(64))
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class TimeEfficiencyMetric(Base):
    __tablename__ = "time_efficiency_metrics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    study_arm_id: Mapped[int] = mapped_column(ForeignKey("study_arms.id"), nullable=False)
    total_elapsed_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    total_active_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    total_idle_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    segmentation_editing_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    classification_review_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    grading_review_seconds: Mapped[Decimal | None] = mapped_column(Numeric)
    total_interaction_events: Mapped[int | None] = mapped_column(Integer)
    brush_draw_count: Mapped[int | None] = mapped_column(Integer)
    erase_count: Mapped[int | None] = mapped_column(Integer)
    undo_count: Mapped[int | None] = mapped_column(Integer)
    redo_count: Mapped[int | None] = mapped_column(Integer)
    save_count: Mapped[int | None] = mapped_column(Integer)
    autosave_count: Mapped[int | None] = mapped_column(Integer)
    segmentation_versions_count: Mapped[int | None] = mapped_column(Integer)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class ExperimentResult(TimestampMixin, Base):
    __tablename__ = "experiment_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    study_arm_id: Mapped[int] = mapped_column(ForeignKey("study_arms.id"), nullable=False)
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"))
    final_segmentation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("segmentation_versions.id"))
    diagnostic_review_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("diagnostic_reviews.id"))
    segmentation_metric_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("segmentation_metrics.id"))
    diagnostic_metric_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("diagnostic_metrics.id"))
    time_metric_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("time_efficiency_metrics.id"))
    is_included_in_analysis: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
