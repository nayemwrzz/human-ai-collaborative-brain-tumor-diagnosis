from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.annotation import AnnotationSession
from app.models.assignment import Assignment
from app.models.case import Case, CaseFile


class AssignmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: UUID) -> list[Assignment]:
        return list(
            self.db.scalars(
                select(Assignment)
                .options(
                    selectinload(Assignment.status),
                    selectinload(Assignment.study_arm),
                    selectinload(Assignment.case)
                    .selectinload(Case.files)
                    .selectinload(CaseFile.modality_type),
                    selectinload(Assignment.case)
                    .selectinload(Case.files)
                    .selectinload(CaseFile.storage_object),
                )
                .where(
                    Assignment.user_id == user_id,
                    Assignment.cancelled_at.is_(None),
                    Assignment.case.has(Case.deleted_at.is_(None)),
                )
                .order_by(Assignment.assigned_at.desc())
            )
        )

    def get(self, assignment_id: UUID) -> Assignment | None:
        return self.db.scalar(
            select(Assignment)
            .options(
                selectinload(Assignment.status),
                selectinload(Assignment.study_arm),
                selectinload(Assignment.case)
                .selectinload(Case.files)
                .selectinload(CaseFile.modality_type),
                selectinload(Assignment.case)
                .selectinload(Case.files)
                .selectinload(CaseFile.storage_object),
            )
            .where(Assignment.id == assignment_id, Assignment.case.has(Case.deleted_at.is_(None)))
        )

    def create(self, assignment: Assignment) -> Assignment:
        self.db.add(assignment)
        self.db.flush()
        return assignment

    def next_session_number(self, assignment_id: UUID) -> int:
        current = self.db.scalar(
            select(func.max(AnnotationSession.session_number)).where(AnnotationSession.assignment_id == assignment_id)
        )
        return int(current or 0) + 1
