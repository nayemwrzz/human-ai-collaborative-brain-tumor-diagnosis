from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin_or_researcher
from app.models.user import User
from app.schemas.admin import (
    AdminAssignmentActionResponse,
    AdminAssignmentCreateRequest,
    AdminAssignmentRead,
    AdminCaseDetailRead,
    AdminCaseUpdateRequest,
    AdminDashboardSummaryRead,
    ExpertUserRead,
    PaginatedAdminAssignmentsRead,
    PaginatedAdminCasesRead,
    PaginatedAdminExpertSessionsRead,
    PatientUploadResponse,
)
from app.services.admin_service import AdminService

router = APIRouter()


@router.get("/dashboard", response_model=AdminDashboardSummaryRead, response_model_by_alias=True)
def dashboard(
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminDashboardSummaryRead:
    return AdminService(db).dashboard_summary()


@router.get("/cases", response_model=PaginatedAdminCasesRead, response_model_by_alias=True)
def list_cases(
    search: str | None = None,
    dataset_source: str | None = None,
    status: str | None = None,
    ready_for_assignment: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> PaginatedAdminCasesRead:
    return AdminService(db).list_cases(
        search=search,
        dataset_source=dataset_source,
        status_code=status,
        ready_for_assignment=ready_for_assignment,
        page=page,
        page_size=page_size,
    )


@router.get("/sessions", response_model=PaginatedAdminExpertSessionsRead, response_model_by_alias=True)
def list_expert_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> PaginatedAdminExpertSessionsRead:
    return AdminService(db).list_expert_sessions(page=page, page_size=page_size)


@router.post("/cases/upload-patient", response_model=PatientUploadResponse, response_model_by_alias=True)
async def upload_patient(
    dataset_name: str = Form(...),
    patient_id: str = Form(...),
    tumor_type_id: int = Form(...),
    who_grade_id: int = Form(...),
    notes: str | None = Form(None),
    active_ground_truth_filename: str | None = Form(None),
    duplicate_strategy: str = Form("ERROR"),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> PatientUploadResponse:
    return await AdminService(db).upload_patient(
        dataset_name=dataset_name,
        patient_id=patient_id,
        tumor_type_id=tumor_type_id,
        who_grade_id=who_grade_id,
        notes=notes,
        active_ground_truth_filename=active_ground_truth_filename,
        duplicate_strategy=duplicate_strategy,
        files=files,
        user=current_user,
    )


@router.get("/cases/{case_id}", response_model=AdminCaseDetailRead, response_model_by_alias=True)
def get_case(
    case_id: UUID,
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminCaseDetailRead:
    return AdminService(db).get_case_detail(case_id)


@router.post("/cases/{case_id}/files", response_model=PatientUploadResponse, response_model_by_alias=True)
async def upload_case_files(
    case_id: UUID,
    active_ground_truth_filename: str | None = Form(None),
    duplicate_strategy: str = Form("ADD_MISSING_ONLY"),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> PatientUploadResponse:
    return await AdminService(db).upload_case_files(
        case_id=case_id,
        active_ground_truth_filename=active_ground_truth_filename,
        duplicate_strategy=duplicate_strategy,
        files=files,
        user=current_user,
    )


@router.patch("/cases/{case_id}", response_model=AdminCaseDetailRead, response_model_by_alias=True)
def update_case(
    case_id: UUID,
    payload: AdminCaseUpdateRequest,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminCaseDetailRead:
    return AdminService(db).update_case(case_id, payload, current_user)


@router.delete("/cases/{case_id}", response_model=dict)
def delete_case(
    case_id: UUID,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return AdminService(db).delete_case(case_id, current_user)


@router.get("/assignments", response_model=PaginatedAdminAssignmentsRead, response_model_by_alias=True)
def list_assignments(
    status: str | None = None,
    expert_id: UUID | None = None,
    case_id: UUID | None = None,
    study_arm: str | None = None,
    dataset_source: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> PaginatedAdminAssignmentsRead:
    items, total = AdminService(db).list_assignments(
        status_code=status,
        expert_id=expert_id,
        case_id=case_id,
        study_arm=study_arm,
        dataset_source=dataset_source,
        page=page,
        page_size=page_size,
    )
    return PaginatedAdminAssignmentsRead(items=items, total=total, page=page, page_size=page_size)


@router.post("/assignments", response_model=AdminAssignmentRead, response_model_by_alias=True)
def create_assignment(
    payload: AdminAssignmentCreateRequest,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminAssignmentRead:
    return AdminService(db).create_assignment(payload, current_user)


@router.get("/assignments/{assignment_id}", response_model=AdminAssignmentRead, response_model_by_alias=True)
def get_assignment(
    assignment_id: UUID,
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminAssignmentRead:
    return AdminService(db).get_assignment_detail(assignment_id)


@router.patch("/assignments/{assignment_id}/cancel", response_model=AdminAssignmentActionResponse, response_model_by_alias=True)
def cancel_assignment(
    assignment_id: UUID,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminAssignmentActionResponse:
    return AdminAssignmentActionResponse(assignment=AdminService(db).cancel_assignment(assignment_id, current_user))


@router.patch("/assignments/{assignment_id}/approve", response_model=AdminAssignmentActionResponse, response_model_by_alias=True)
def approve_assignment(
    assignment_id: UUID,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminAssignmentActionResponse:
    return AdminAssignmentActionResponse(assignment=AdminService(db).approve_assignment(assignment_id, current_user))


@router.patch("/assignments/{assignment_id}/reject", response_model=AdminAssignmentActionResponse, response_model_by_alias=True)
def reject_assignment(
    assignment_id: UUID,
    feedback: str | None = None,
    current_user: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> AdminAssignmentActionResponse:
    return AdminAssignmentActionResponse(assignment=AdminService(db).reject_assignment(assignment_id, current_user, feedback))


@router.get("/users/experts", response_model=list[ExpertUserRead], response_model_by_alias=True)
def experts(
    _: User = Depends(require_admin_or_researcher),
    db: Session = Depends(get_db),
) -> list[ExpertUserRead]:
    return AdminService(db).list_experts()
