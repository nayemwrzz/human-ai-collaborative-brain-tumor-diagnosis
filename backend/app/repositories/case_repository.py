from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.case import Case, CaseFile


class CaseRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, case: Case) -> Case:
        self.db.add(case)
        self.db.flush()
        return case

    def get(self, case_id: UUID) -> Case | None:
        return self.db.scalar(
            select(Case)
            .options(selectinload(Case.files).selectinload(CaseFile.modality_type), selectinload(Case.files).selectinload(CaseFile.storage_object))
            .where(Case.id == case_id, Case.deleted_at.is_(None))
        )

    def get_by_code(self, case_code: str) -> Case | None:
        return self.db.scalar(select(Case).where(Case.case_code == case_code, Case.deleted_at.is_(None)))

    def list_cases(
        self,
        *,
        search: str | None = None,
        dataset_source: str | None = None,
        status_code: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Case], int]:
        stmt = (
            select(Case)
            .options(
                selectinload(Case.status),
                selectinload(Case.ground_truth_tumor_type),
                selectinload(Case.ground_truth_grade),
                selectinload(Case.files).selectinload(CaseFile.modality_type),
                selectinload(Case.files).selectinload(CaseFile.storage_object),
            )
            .where(Case.deleted_at.is_(None))
        )
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(Case.case_code.ilike(pattern))
        if dataset_source:
            stmt = stmt.where(Case.dataset_source == dataset_source)
        if status_code:
            stmt = stmt.where(Case.status.has(code=status_code))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            self.db.scalars(
                stmt.order_by(Case.created_at.desc())
                .offset((max(page, 1) - 1) * max(page_size, 1))
                .limit(max(min(page_size, 100), 1))
            )
        )
        return rows, int(total)

    def add_case_file(self, case_file: CaseFile) -> CaseFile:
        self.db.add(case_file)
        self.db.flush()
        return case_file

    def get_case_file_by_storage_object(self, storage_object_id: UUID) -> CaseFile | None:
        return self.db.scalar(
            select(CaseFile)
            .options(selectinload(CaseFile.modality_type), selectinload(CaseFile.case))
            .where(CaseFile.storage_object_id == storage_object_id)
        )
