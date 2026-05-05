from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.assignment import AssignmentRead
from app.services.assignment_service import AssignmentService

router = APIRouter()


@router.get("", response_model=list[AssignmentRead], response_model_by_alias=True)
def list_assignments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AssignmentRead]:
    return AssignmentService(db).list_for_expert(current_user)


@router.get("/{assignment_id}", response_model=AssignmentRead, response_model_by_alias=True)
def get_assignment(
    assignment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssignmentRead:
    return AssignmentService(db).get_for_expert(assignment_id, current_user)
