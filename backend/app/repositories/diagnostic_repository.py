from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.diagnostic import DiagnosticReview


class DiagnosticRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, review: DiagnosticReview) -> DiagnosticReview:
        self.db.add(review)
        self.db.flush()
        return review

    def final_for_assignment(self, assignment_id: UUID) -> DiagnosticReview | None:
        return self.db.scalar(
            select(DiagnosticReview).where(DiagnosticReview.assignment_id == assignment_id, DiagnosticReview.is_final.is_(True))
        )
