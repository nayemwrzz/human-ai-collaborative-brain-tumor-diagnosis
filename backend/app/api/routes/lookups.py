from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.repositories.lookup_repository import LookupRepository
from app.schemas.lookup import AssignmentStatusRead, ModalityRead, StudyArmRead, TumorTypeRead, WhoGradeRead

router = APIRouter()


@router.get("/tumor-types", response_model=list[TumorTypeRead])
def tumor_types(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[TumorTypeRead]:
    return list(LookupRepository(db).tumor_types())


@router.get("/who-grades", response_model=list[WhoGradeRead])
def who_grades(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[WhoGradeRead]:
    return [grade for grade in LookupRepository(db).who_grades() if grade.code in {"GRADE_2", "GRADE_3", "GRADE_4"}]


@router.get("/modalities", response_model=list[ModalityRead])
def modalities(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ModalityRead]:
    return list(LookupRepository(db).modalities())


@router.get("/modality-types", response_model=list[ModalityRead])
def modality_types(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ModalityRead]:
    return list(LookupRepository(db).modalities())


@router.get("/study-arms", response_model=list[StudyArmRead])
def study_arms(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[StudyArmRead]:
    return list(LookupRepository(db).study_arms())


@router.get("/assignment-statuses", response_model=list[AssignmentStatusRead])
def assignment_statuses(_: object = Depends(get_current_user), db: Session = Depends(get_db)) -> list[AssignmentStatusRead]:
    return list(LookupRepository(db).assignment_statuses())
