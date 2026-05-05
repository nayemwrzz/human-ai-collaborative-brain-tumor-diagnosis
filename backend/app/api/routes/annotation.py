from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_expert_user
from app.models.user import User
from app.schemas.annotation import (
    AnnotationDraftResponse,
    AnnotationStartResponse,
    AnnotationSubmitResponse,
)
from app.services.annotation_service import AnnotationService

router = APIRouter()


@router.post("/{assignment_id}/start", response_model=AnnotationStartResponse)
def start_annotation(
    assignment_id: UUID,
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AnnotationStartResponse:
    return AnnotationService(db).start(assignment_id, current_user)


@router.post("/{assignment_id}/save-draft", response_model=AnnotationDraftResponse, response_model_by_alias=True)
async def save_draft(
    assignment_id: UUID,
    session_id: UUID = Form(...),
    segmentation_file: UploadFile | None = File(None),
    mask_file: UploadFile | None = File(None),
    mask_shape: str | None = Form(None),
    source_file_id: UUID | None = Form(None),
    slice_start: int | None = Form(None),
    slice_end: int | None = Form(None),
    slice_indices: str | None = Form(None),
    current_slice: int | None = Form(None),
    brush_draw_count: int = Form(0),
    erase_count: int = Form(0),
    undo_count: int = Form(0),
    redo_count: int = Form(0),
    save_count: int = Form(0),
    slice_navigation_count: int = Form(0),
    notes: str | None = Form(None),
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AnnotationDraftResponse:
    return await AnnotationService(db).save_draft(
        assignment_id=assignment_id,
        session_id=session_id,
        segmentation_file=segmentation_file,
        mask_file=mask_file,
        mask_shape=mask_shape,
        source_file_id=source_file_id,
        slice_start=slice_start,
        slice_end=slice_end,
        slice_indices=slice_indices,
        current_slice=current_slice,
        user=current_user,
        brush_draw_count=brush_draw_count,
        erase_count=erase_count,
        undo_count=undo_count,
        redo_count=redo_count,
        save_count=save_count,
        slice_navigation_count=slice_navigation_count,
        notes=notes,
    )


@router.post("/{assignment_id}/submit", response_model=AnnotationSubmitResponse, response_model_by_alias=True)
async def submit_annotation(
    assignment_id: UUID,
    session_id: UUID = Form(...),
    final_segmentation_file: UploadFile | None = File(None),
    mask_file: UploadFile | None = File(None),
    mask_shape: str | None = Form(None),
    source_file_id: UUID | None = Form(None),
    slice_start: int | None = Form(None),
    slice_end: int | None = Form(None),
    slice_indices: str | None = Form(None),
    selected_tumor_type_id: int = Form(...),
    selected_who_grade_id: int = Form(...),
    started_at: datetime = Form(...),
    submitted_at: datetime = Form(...),
    total_time_seconds: int = Form(...),
    brush_draw_count: int = Form(0),
    erase_count: int = Form(0),
    undo_count: int = Form(0),
    redo_count: int = Form(0),
    save_count: int = Form(0),
    slice_navigation_count: int = Form(0),
    notes: str | None = Form(None),
    current_user: User = Depends(require_expert_user),
    db: Session = Depends(get_db),
) -> AnnotationSubmitResponse:
    return await AnnotationService(db).submit(
        assignment_id=assignment_id,
        session_id=session_id,
        final_segmentation_file=final_segmentation_file,
        mask_file=mask_file,
        mask_shape=mask_shape,
        source_file_id=source_file_id,
        slice_start=slice_start,
        slice_end=slice_end,
        slice_indices=slice_indices,
        selected_tumor_type_id=selected_tumor_type_id,
        selected_who_grade_id=selected_who_grade_id,
        started_at=started_at,
        submitted_at=submitted_at,
        total_time_seconds=total_time_seconds,
        brush_draw_count=brush_draw_count,
        erase_count=erase_count,
        undo_count=undo_count,
        redo_count=redo_count,
        save_count=save_count,
        slice_navigation_count=slice_navigation_count,
        notes=notes,
        user=current_user,
    )
