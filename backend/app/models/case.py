import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now
from app.models.lookup import CaseStatus, ModalityType, TumorType, WhoGrade
from app.models.storage import StorageObject
from app.models.user import User


class Case(TimestampMixin, Base):
    __tablename__ = "cases"
    __table_args__ = (
        Index("ix_cases_case_code", "case_code"),
        Index("ix_cases_status_id", "status_id"),
        Index("ix_cases_ground_truth_tumor_type_id", "ground_truth_tumor_type_id"),
        Index("ix_cases_ground_truth_grade_id", "ground_truth_grade_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    patient_anonymized_id: Mapped[str | None] = mapped_column(String(128))
    dataset_source: Mapped[str | None] = mapped_column(String(255))
    external_dataset_case_id: Mapped[str | None] = mapped_column(String(255))
    status_id: Mapped[int] = mapped_column(ForeignKey("case_statuses.id"), nullable=False)
    ground_truth_tumor_type_id: Mapped[int | None] = mapped_column(ForeignKey("tumor_types.id"))
    ground_truth_grade_id: Mapped[int | None] = mapped_column(ForeignKey("who_grades.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    status: Mapped[CaseStatus] = relationship()
    ground_truth_tumor_type: Mapped[TumorType | None] = relationship(foreign_keys=[ground_truth_tumor_type_id])
    ground_truth_grade: Mapped[WhoGrade | None] = relationship(foreign_keys=[ground_truth_grade_id])
    creator: Mapped[User | None] = relationship()
    files: Mapped[list["CaseFile"]] = relationship(back_populates="case")


class CaseFile(Base):
    __tablename__ = "case_files"
    __table_args__ = (
        UniqueConstraint("case_id", "modality_type_id", "storage_object_id", name="uq_case_files_case_modality_object"),
        Index("ix_case_files_case_id", "case_id"),
        Index("ix_case_files_modality_type_id", "modality_type_id"),
        Index("ix_case_files_storage_object_id", "storage_object_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    modality_type_id: Mapped[int] = mapped_column(ForeignKey("modality_types.id"), nullable=False)
    storage_object_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("storage_objects.id"),
        nullable=False,
    )
    file_role: Mapped[str] = mapped_column(String(32), default="INPUT", nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_registered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_brain_extracted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    image_shape_x: Mapped[int | None] = mapped_column(Integer)
    image_shape_y: Mapped[int | None] = mapped_column(Integer)
    image_shape_z: Mapped[int | None] = mapped_column(Integer)
    voxel_spacing_x: Mapped[Decimal | None] = mapped_column(Numeric)
    voxel_spacing_y: Mapped[Decimal | None] = mapped_column(Numeric)
    voxel_spacing_z: Mapped[Decimal | None] = mapped_column(Numeric)
    orientation: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    case: Mapped[Case] = relationship(back_populates="files")
    modality_type: Mapped[ModalityType] = relationship()
    storage_object: Mapped[StorageObject] = relationship()
