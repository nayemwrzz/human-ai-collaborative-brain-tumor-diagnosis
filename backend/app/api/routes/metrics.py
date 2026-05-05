from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.metrics import ExpertSummaryRead, MetricResultRead
from app.services.metrics_service import MetricsService

router = APIRouter()


@router.post("/calculate/{assignment_id}", response_model=MetricResultRead, response_model_by_alias=True)
def calculate_metrics(
    assignment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MetricResultRead:
    return MetricsService(db).calculate_for_assignment(assignment_id, current_user)


@router.get("/expert-summary/{user_id}", response_model=ExpertSummaryRead, response_model_by_alias=True)
def get_expert_summary(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpertSummaryRead:
    return MetricsService(db).get_expert_summary(user_id, current_user)
