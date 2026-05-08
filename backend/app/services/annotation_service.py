from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai import AiDiagnosticOutput
from app.models.annotation import AnnotationSession
from app.models.diagnostic import DiagnosticReview
from app.models.segmentation import SegmentationVersion
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.lookup_repository import LookupRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.schemas.annotation import (
    AnnotationDraftResponse,
    AnnotationStartResponse,
    AnnotationSubmitResponse,
)
from app.services.metrics_service import MetricsService
from app.services.nifti_service import NiftiMaskService
from app.services.storage_service import StorageService


class AnnotationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.assignment_repository = AssignmentRepository(db)
        self.lookup_repository = LookupRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.storage_service = StorageService(db)
        self.nifti_mask_service = NiftiMaskService(db)

    def start(self, assignment_id: UUID, user: User) -> AnnotationStartResponse:
        assignment = self._get_owned_assignment(assignment_id, user)
        self._ensure_editable(assignment)
        now = datetime.now(timezone.utc)
        if assignment.started_at is None:
            assignment.started_at = now

        in_progress = self.lookup_repository.assignment_status_by_code("IN_PROGRESS")
        case_in_progress = self.lookup_repository.case_status_by_code("IN_PROGRESS")
        if assignment.status.code == "ASSIGNED" and in_progress is not None:
            assignment.status_id = in_progress.id
        if case_in_progress is not None and assignment.case.status.code in {"ASSIGNED", "READY"}:
            assignment.case.status_id = case_in_progress.id

        session = AnnotationSession(
            assignment_id=assignment.id,
            case_id=assignment.case_id,
            user_id=user.id,
            session_number=self.assignment_repository.next_session_number(assignment.id),
            started_at=now,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)

        return AnnotationStartResponse(
            assignment_id=str(assignment.id),
            session_id=session.id,
            started_at=session.started_at,
            draft_segmentation_object_key=self._draft_key_for_assignment(assignment, 1),
        )

    async def save_draft(
        self,
        assignment_id: UUID,
        session_id: UUID,
        segmentation_file: UploadFile | None,
        mask_file: UploadFile | None,
        mask_shape: str | None,
        source_file_id: UUID | None,
        slice_start: int | None,
        slice_end: int | None,
        slice_indices: str | None,
        current_slice: int | None,
        user: User,
        brush_draw_count: int = 0,
        erase_count: int = 0,
        undo_count: int = 0,
        redo_count: int = 0,
        save_count: int = 0,
        slice_navigation_count: int = 0,
        notes: str | None = None,
    ) -> AnnotationDraftResponse:
        assignment = self._get_owned_assignment(assignment_id, user)
        self._ensure_editable(assignment)
        session = self._get_session(session_id, assignment.id, user.id)
        version_number = self.segmentation_repository.next_version_number(assignment.id)
        object_key = self._draft_key_for_assignment(assignment, version_number)
        storage_object = None
        try:
            storage_object = await self._upload_segmentation(
                upload_file=segmentation_file,
                mask_file=mask_file,
                mask_shape=mask_shape,
                source_file_id=source_file_id,
                slice_start=slice_start,
                slice_end=slice_end,
                slice_indices=slice_indices,
                object_key=object_key,
                user_id=user.id,
                metadata_json={
                    "assignment_id": str(assignment.id),
                    "session_id": str(session.id),
                    "notes": notes,
                    "current_slice": current_slice,
                    "binary_mask": mask_file is not None,
                },
            )
            source_type = self.lookup_repository.segmentation_source_by_code("AUTOSAVE")
            if source_type is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Segmentation source lookup missing")
            segmentation = self.segmentation_repository.create(
                SegmentationVersion(
                    assignment_id=assignment.id,
                    session_id=session.id,
                    case_id=assignment.case_id,
                    user_id=user.id,
                    source_type_id=source_type.id,
                    storage_object_id=storage_object.id,
                    version_number=version_number,
                    is_final=False,
                    edit_count=brush_draw_count + erase_count + undo_count + redo_count,
                    save_reason="draft",
                    metadata_json={
                        "interaction_counts": {
                            "brush_draw_count": brush_draw_count,
                            "erase_count": erase_count,
                            "undo_count": undo_count,
                            "redo_count": redo_count,
                            "save_count": save_count,
                            "slice_navigation_count": slice_navigation_count,
                        },
                        "notes": notes,
                    },
                )
            )
            session.metadata_json = {
                **(session.metadata_json or {}),
                "last_interaction_counts": {
                    "brush_draw_count": brush_draw_count,
                    "erase_count": erase_count,
                    "undo_count": undo_count,
                    "redo_count": redo_count,
                    "save_count": save_count,
                    "slice_navigation_count": slice_navigation_count,
                },
            }
            self.db.commit()
            return AnnotationDraftResponse(
                assignment_id=str(assignment.id),
                session_id=session.id,
                saved_at=segmentation.created_at,
                draft_segmentation_object_key=object_key,
                segmentation_version_id=segmentation.id,
            )
        except Exception:
            self.db.rollback()
            if storage_object is not None:
                try:
                    self.storage_service.delete_object(storage_object.object_key)
                except Exception:
                    pass
            raise

    async def submit(
        self,
        assignment_id: UUID,
        session_id: UUID,
        final_segmentation_file: UploadFile | None,
        mask_file: UploadFile | None,
        mask_shape: str | None,
        source_file_id: UUID | None,
        slice_start: int | None,
        slice_end: int | None,
        slice_indices: str | None,
        selected_tumor_type_id: int,
        selected_who_grade_id: int,
        started_at: datetime,
        submitted_at: datetime,
        total_time_seconds: int,
        brush_draw_count: int,
        erase_count: int,
        undo_count: int,
        redo_count: int,
        save_count: int,
        slice_navigation_count: int,
        notes: str | None,
        user: User,
    ) -> AnnotationSubmitResponse:
        assignment = self._get_owned_assignment(assignment_id, user)
        self._ensure_editable(assignment)
        session = self._get_session(session_id, assignment.id, user.id)
        tumor_type = self.lookup_repository.tumor_type(selected_tumor_type_id)
        grade = self.lookup_repository.who_grade(selected_who_grade_id)
        if tumor_type is None or not tumor_type.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tumor type")
        if grade is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid WHO grade")

        object_key = self._final_key(assignment)
        storage_object = None
        try:
            storage_object = await self._upload_segmentation(
                upload_file=final_segmentation_file,
                mask_file=mask_file,
                mask_shape=mask_shape,
                source_file_id=source_file_id,
                slice_start=slice_start,
                slice_end=slice_end,
                slice_indices=slice_indices,
                object_key=object_key,
                user_id=user.id,
                metadata_json={
                    "assignment_id": str(assignment.id),
                    "session_id": str(session.id),
                    "final": True,
                    "binary_mask": mask_file is not None,
                },
            )
            source_code = "HUMAN_EDITED_AI" if user.role.code == "AI_POWERED_EXPERT" else "HUMAN_MANUAL"
            source_type = self.lookup_repository.segmentation_source_by_code(source_code)
            submitted_status = self.lookup_repository.assignment_status_by_code("SUBMITTED")
            submitted_case_status = self.lookup_repository.case_status_by_code("SUBMITTED")
            if source_type is None or submitted_status is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Required lookup missing")

            version_number = self.segmentation_repository.next_version_number(assignment.id)
            ai_initial_segmentation = None
            ai_diagnostic = None
            if user.role.code == "AI_POWERED_EXPERT" and assignment.ai_run_id is not None:
                ai_initial_segmentation = self.db.scalar(
                    select(SegmentationVersion)
                    .where(
                        SegmentationVersion.assignment_id == assignment.id,
                        SegmentationVersion.ai_run_id == assignment.ai_run_id,
                    )
                    .order_by(SegmentationVersion.created_at.desc())
                    .limit(1)
                )
                ai_diagnostic = self.db.scalar(
                    select(AiDiagnosticOutput).where(AiDiagnosticOutput.ai_run_id == assignment.ai_run_id).limit(1)
                )
            segmentation = self.segmentation_repository.create(
                SegmentationVersion(
                    assignment_id=assignment.id,
                    session_id=session.id,
                    case_id=assignment.case_id,
                    user_id=user.id,
                    ai_run_id=assignment.ai_run_id if user.role.code == "AI_POWERED_EXPERT" else None,
                    source_type_id=source_type.id,
                    parent_segmentation_id=ai_initial_segmentation.id if ai_initial_segmentation else None,
                    storage_object_id=storage_object.id,
                    version_number=version_number,
                    is_final=True,
                    edit_count=brush_draw_count + erase_count + undo_count + redo_count,
                    save_reason="final_submit",
                    metadata_json={
                        "interaction_counts": {
                            "brush_draw_count": brush_draw_count,
                            "erase_count": erase_count,
                            "undo_count": undo_count,
                            "redo_count": redo_count,
                            "save_count": save_count,
                            "slice_navigation_count": slice_navigation_count,
                        }
                    },
                )
            )
            review = DiagnosticReview(
                assignment_id=assignment.id,
                case_id=assignment.case_id,
                user_id=user.id,
                ai_run_id=assignment.ai_run_id if user.role.code == "AI_POWERED_EXPERT" else None,
                ai_predicted_tumor_type_id=ai_diagnostic.predicted_tumor_type_id if ai_diagnostic else None,
                ai_tumor_type_confidence=ai_diagnostic.tumor_type_confidence if ai_diagnostic else None,
                ai_predicted_grade_id=ai_diagnostic.predicted_grade_id if ai_diagnostic else None,
                ai_grade_confidence=ai_diagnostic.grade_confidence if ai_diagnostic else None,
                expert_final_tumor_type_id=tumor_type.id,
                expert_final_grade_id=grade.id,
                expert_agreed_with_ai_classification=(
                    ai_diagnostic.predicted_tumor_type_id == tumor_type.id if ai_diagnostic and ai_diagnostic.predicted_tumor_type_id else None
                ),
                expert_agreed_with_ai_grade=(
                    ai_diagnostic.predicted_grade_id == grade.id if ai_diagnostic and ai_diagnostic.predicted_grade_id else None
                ),
                notes=notes,
            )
            self.db.add(review)

            assignment.status_id = submitted_status.id
            if submitted_case_status is not None:
                assignment.case.status_id = submitted_case_status.id
            assignment.submitted_at = submitted_at
            session.status = "ENDED"
            session.ended_at = submitted_at
            session.total_elapsed_seconds = total_time_seconds
            session.total_active_seconds = total_time_seconds
            session.total_idle_seconds = 0
            session.metadata_json = {
                **(session.metadata_json or {}),
                "started_at_client": started_at.isoformat(),
                "submitted_at_client": submitted_at.isoformat(),
                "interaction_counts": {
                    "brush_draw_count": brush_draw_count,
                    "erase_count": erase_count,
                    "undo_count": undo_count,
                    "redo_count": redo_count,
                    "save_count": save_count,
                    "slice_navigation_count": slice_navigation_count,
                },
            }
            self.db.flush()
            metrics = MetricsService(self.db).calculate_assignment_metrics(assignment.id, commit=False)
            self.db.commit()
            return AnnotationSubmitResponse(
                assignment_id=str(assignment.id),
                case_id=assignment.case.case_code,
                status="SUBMITTED",
                submitted_at=submitted_at,
                final_segmentation_object_key=object_key,
                segmentation_version_id=segmentation.id,
                diagnostic_review_id=review.id,
                metrics=metrics,
            )
        except Exception:
            self.db.rollback()
            if storage_object is not None:
                try:
                    self.storage_service.delete_object(storage_object.object_key)
                except Exception:
                    pass
            raise

    def _get_owned_assignment(self, assignment_id: UUID, user: User):
        assignment = self.assignment_repository.get(assignment_id)
        if assignment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        if assignment.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assignment is not assigned to this user")
        return assignment

    @staticmethod
    def _ensure_editable(assignment) -> None:
        if assignment.status.code in {"SUBMITTED", "APPROVED", "COMPLETED"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This case has already been submitted and can no longer be edited.",
            )

    def _get_session(self, session_id: UUID, assignment_id: UUID, user_id: UUID) -> AnnotationSession:
        session = self.db.get(AnnotationSession, session_id)
        if session is None or session.assignment_id != assignment_id or session.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Annotation session not found")
        return session

    @staticmethod
    def _dataset_case_prefix(assignment) -> str:
        dataset = assignment.case.dataset_source or "UNKNOWN_DATASET"
        return f"{dataset}/{assignment.case.case_code}"

    @staticmethod
    def _draft_key(case_code: str, assignment_id: UUID, version_number: int) -> str:
        # Kept for response compatibility in start() before assignment object-key context is available.
        return f"cases/{case_code}/annotations/{assignment_id}/drafts/draft_{version_number:03d}.nii.gz"

    def _draft_key_for_assignment(self, assignment, version_number: int) -> str:
        return f"{self._dataset_case_prefix(assignment)}/annotations/{assignment.id}/drafts/draft_{version_number:03d}.nii.gz"

    def _final_key(self, assignment) -> str:
        return f"{self._dataset_case_prefix(assignment)}/annotations/{assignment.id}/final/final_segmentation.nii.gz"

    async def _upload_segmentation(
        self,
        *,
        upload_file: UploadFile | None,
        mask_file: UploadFile | None,
        mask_shape: str | None,
        source_file_id: UUID | None,
        slice_start: int | None,
        slice_end: int | None,
        slice_indices: str | None,
        object_key: str,
        user_id: UUID,
        metadata_json: dict,
    ):
        if mask_file is not None:
            if mask_shape is None or source_file_id is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="mask_shape and source_file_id are required when uploading raw mask bytes",
                )
            nifti_bytes = await self.nifti_mask_service.build_mask_nifti_from_upload(
                mask_file=mask_file,
                mask_shape=mask_shape,
                source_file_id=source_file_id,
                slice_start=slice_start,
                slice_end=slice_end,
                slice_indices=slice_indices,
            )
            return self.storage_service.upload_file(
                file_data=nifti_bytes,
                object_key=object_key,
                content_type="application/gzip",
                original_filename=object_key.rsplit("/", 1)[-1],
                created_by_user_id=user_id,
                metadata_json=metadata_json,
            )
        if upload_file is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="segmentation_file or mask_file is required")
        return await self.storage_service.upload_uploadfile(
            upload_file,
            object_key,
            user_id,
            metadata_json=metadata_json,
        )
