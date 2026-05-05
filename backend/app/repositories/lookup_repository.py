from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lookup import (
    AssignmentStatus,
    CaseStatus,
    ModalityType,
    Role,
    SegmentationSourceType,
    StudyArm,
    TumorType,
    UserStatus,
    WhoGrade,
)


class LookupRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def role_by_code(self, code: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.code == code))

    def user_status_by_code(self, code: str) -> UserStatus | None:
        return self.db.scalar(select(UserStatus).where(UserStatus.code == code))

    def case_status_by_code(self, code: str) -> CaseStatus | None:
        return self.db.scalar(select(CaseStatus).where(CaseStatus.code == code))

    def assignment_status_by_code(self, code: str) -> AssignmentStatus | None:
        return self.db.scalar(select(AssignmentStatus).where(AssignmentStatus.code == code))

    def study_arm_by_code(self, code: str) -> StudyArm | None:
        return self.db.scalar(select(StudyArm).where(StudyArm.code == code))

    def modality_by_code(self, code: str) -> ModalityType | None:
        return self.db.scalar(select(ModalityType).where(ModalityType.code == code))

    def segmentation_source_by_code(self, code: str) -> SegmentationSourceType | None:
        return self.db.scalar(select(SegmentationSourceType).where(SegmentationSourceType.code == code))

    def tumor_type(self, tumor_type_id: int) -> TumorType | None:
        return self.db.get(TumorType, tumor_type_id)

    def who_grade(self, grade_id: int) -> WhoGrade | None:
        return self.db.get(WhoGrade, grade_id)

    def tumor_types(self) -> list[TumorType]:
        return list(self.db.scalars(select(TumorType).where(TumorType.is_active.is_(True)).order_by(TumorType.id)))

    def who_grades(self) -> list[WhoGrade]:
        return list(self.db.scalars(select(WhoGrade).order_by(WhoGrade.id)))

    def modalities(self) -> list[ModalityType]:
        return list(self.db.scalars(select(ModalityType).order_by(ModalityType.id)))

    def study_arms(self) -> list[StudyArm]:
        return list(self.db.scalars(select(StudyArm).order_by(StudyArm.id)))

    def assignment_statuses(self) -> list[AssignmentStatus]:
        return list(self.db.scalars(select(AssignmentStatus).order_by(AssignmentStatus.id)))
