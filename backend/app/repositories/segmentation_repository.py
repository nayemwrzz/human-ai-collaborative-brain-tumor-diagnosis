from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.segmentation import SegmentationVersion


class SegmentationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def next_version_number(self, assignment_id: UUID) -> int:
        current = self.db.scalar(
            select(func.max(SegmentationVersion.version_number)).where(SegmentationVersion.assignment_id == assignment_id)
        )
        return int(current or 0) + 1

    def create(self, segmentation: SegmentationVersion) -> SegmentationVersion:
        self.db.add(segmentation)
        self.db.flush()
        return segmentation

    def latest_for_assignment(self, assignment_id: UUID, *, is_final: bool | None = None) -> SegmentationVersion | None:
        stmt = (
            select(SegmentationVersion)
            .options(selectinload(SegmentationVersion.storage_object))
            .where(SegmentationVersion.assignment_id == assignment_id)
            .order_by(SegmentationVersion.version_number.desc(), SegmentationVersion.created_at.desc())
        )
        if is_final is not None:
            stmt = stmt.where(SegmentationVersion.is_final.is_(is_final))
        return self.db.scalar(stmt.limit(1))

    def active_reference_for_case(self, case_id: UUID) -> SegmentationVersion | None:
        return self.db.scalar(
            select(SegmentationVersion)
            .options(selectinload(SegmentationVersion.storage_object))
            .where(SegmentationVersion.case_id == case_id, SegmentationVersion.is_active_reference.is_(True))
            .limit(1)
        )

    def deactivate_active_reference_for_case(self, case_id: UUID) -> None:
        active = self.active_reference_for_case(case_id)
        if active is not None:
            active.is_active_reference = False
            self.db.flush()

    def get_by_storage_object(self, storage_object_id: UUID) -> SegmentationVersion | None:
        return self.db.scalar(
            select(SegmentationVersion).where(SegmentationVersion.storage_object_id == storage_object_id)
        )
