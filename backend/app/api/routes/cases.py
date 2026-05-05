from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin_or_researcher
from app.repositories.case_repository import CaseRepository
from app.schemas.case import CaseRead

router = APIRouter()


@router.get("/{case_id}", response_model=CaseRead)
def get_case(
    case_id: UUID,
    _: object = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> CaseRead:
    case = CaseRepository(db).get(case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return CaseRead(
        id=case.id,
        case_code=case.case_code,
        patient_anonymized_id=case.patient_anonymized_id,
        dataset_source=case.dataset_source,
        status=case.status.code,
        notes=case.notes,
        created_at=case.created_at,
    )
