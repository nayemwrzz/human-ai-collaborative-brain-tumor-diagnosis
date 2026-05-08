from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_expert_user
from app.models.user import User
from app.schemas.ai import AiResultRead, AiStatusRead, RunAiRequest
from app.services.ai_client_service import AiWorkflowService
from app.services.expert_session_service import ExpertSessionService

router = APIRouter()
expert_router = APIRouter()


@router.get("/status", response_model=AiStatusRead, response_model_by_alias=True)
def ai_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiStatusRead:
    return AiWorkflowService(db).status(current_user)


@expert_router.post(
    "/sessions/{session_id}/cases/{case_id}/run-ai",
    response_model=AiResultRead,
    response_model_by_alias=True,
)
def run_ai_for_session_case(
    session_id: UUID,
    case_id: UUID,
    payload: RunAiRequest,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AiResultRead:
    session = ExpertSessionService(db).get_session(session_id, current_user)
    if not any(item.case_id == case_id for item in session.cases):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case is not part of this session")
    if payload.slice_indices:
        slice_indices = sorted({int(value) for value in payload.slice_indices})
    elif payload.slice_start is not None and payload.slice_end is not None:
        slice_indices = list(range(payload.slice_start, payload.slice_end + 1))
    else:
        slice_indices = session.slice_indices
    return AiWorkflowService(db).run_ai_for_session_case(
        session_id=session_id,
        case_id=case_id,
        user=current_user,
        slice_indices=slice_indices,
        force_rerun=payload.force_rerun,
    )


@expert_router.get(
    "/sessions/{session_id}/cases/{case_id}/ai-result",
    response_model=AiResultRead | None,
    response_model_by_alias=True,
)
def get_ai_result_for_session_case(
    session_id: UUID,
    case_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AiResultRead | None:
    session = ExpertSessionService(db).get_session(session_id, current_user)
    if not any(item.case_id == case_id for item in session.cases):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case is not part of this session")
    return AiWorkflowService(db).get_ai_result_for_session_case(session_id=session_id, case_id=case_id, user=current_user)
