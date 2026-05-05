import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now
from app.models.ai import AiRun
from app.models.annotation import AnnotationSession
from app.models.assignment import Assignment
from app.models.case import Case
from app.models.lookup import SegmentationSourceType
from app.models.storage import StorageObject
from app.models.user import User


class SegmentationVersion(Base):
    __tablename__ = "segmentation_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_segmentation_versions_version_positive"),
        CheckConstraint("edit_count >= 0", name="ck_segmentation_versions_edit_count_nonnegative"),
        Index(
            "uq_segmentation_versions_one_final_per_assignment",
            "assignment_id",
            unique=True,
            postgresql_where=text("is_final IS TRUE AND assignment_id IS NOT NULL"),
        ),
        Index(
            "uq_segmentation_versions_one_active_reference_per_case",
            "case_id",
            unique=True,
            postgresql_where=text("is_active_reference IS TRUE"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("assignments.id"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("annotation_sessions.id"))
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("ai_runs.id"))
    source_type_id: Mapped[int] = mapped_column(ForeignKey("segmentation_source_types.id"), nullable=False)
    parent_segmentation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("segmentation_versions.id"),
    )
    storage_object_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("storage_objects.id"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    label_schema_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_final: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_reference: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active_reference: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tumor_volume_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    edit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    save_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    assignment: Mapped[Assignment | None] = relationship()
    session: Mapped[AnnotationSession | None] = relationship()
    case: Mapped[Case] = relationship()
    user: Mapped[User | None] = relationship(foreign_keys=[user_id])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])
    ai_run: Mapped[AiRun | None] = relationship()
    source_type: Mapped[SegmentationSourceType] = relationship()
    parent_segmentation: Mapped["SegmentationVersion | None"] = relationship(remote_side=[id])
    storage_object: Mapped[StorageObject] = relationship()
