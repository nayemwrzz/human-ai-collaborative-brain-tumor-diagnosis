from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_expert_user
from app.models.user import User
from app.schemas.assignment import AssignmentRead
from app.schemas.expert_session import ExpertQueueCaseRead, ExpertSessionDetailRead, ExpertSessionRead, ExpertSessionStartRequest, ExpertSessionSummaryRead
from app.services.assignment_service import AssignmentService
from app.services.expert_session_service import ExpertSessionService

router = APIRouter()


@router.get("/case-queue", response_model=list[ExpertQueueCaseRead], response_model_by_alias=True)
def case_queue(
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> list[ExpertQueueCaseRead]:
    return ExpertSessionService(db).available_cases(current_user)


@router.post("/sessions/start", response_model=ExpertSessionRead, response_model_by_alias=True)
def start_session(
    payload: ExpertSessionStartRequest,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> ExpertSessionRead:
    return ExpertSessionService(db).start_session(payload, current_user)


@router.get("/sessions", response_model=list[ExpertSessionSummaryRead], response_model_by_alias=True)
def list_sessions(
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> list[ExpertSessionSummaryRead]:
    return ExpertSessionService(db).list_sessions(current_user)


@router.get("/sessions/{session_id}", response_model=ExpertSessionDetailRead, response_model_by_alias=True)
def session_detail(
    session_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> ExpertSessionDetailRead:
    return ExpertSessionService(db).get_session(session_id, current_user)


@router.post("/sessions/{session_id}/finish", response_model=ExpertSessionSummaryRead, response_model_by_alias=True)
def finish_session(
    session_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> ExpertSessionSummaryRead:
    return ExpertSessionService(db).finish_session(session_id, current_user)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> Response:
    ExpertSessionService(db).delete_session(session_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sessions/{session_id}/cases/{case_id}", response_model=AssignmentRead, response_model_by_alias=True)
def session_case_detail(
    session_id: UUID,
    case_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AssignmentRead:
    session = ExpertSessionService(db).get_session(session_id, current_user)
    match = next((item for item in session.cases if item.case_id == case_id), None)
    if match is None:
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case is not part of this session")
    return AssignmentService(db).get_for_expert(match.assignment_id, current_user)


@router.get("/sessions/{session_id}/summary", response_model=ExpertSessionSummaryRead, response_model_by_alias=True)
def session_summary(
    session_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> ExpertSessionSummaryRead:
    return ExpertSessionService(db).calculate_session_summary(session_id, current_user)
