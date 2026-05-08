from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import can_read_assignment
from app.models.assignment import Assignment
from app.models.metrics import DiagnosticMetric, SegmentationMetric, TimeEfficiencyMetric
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.case_repository import CaseRepository
from app.repositories.diagnostic_repository import DiagnosticRepository
from app.repositories.lookup_repository import LookupRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.schemas.assignment import AssignmentCreate, AssignmentRead
from app.schemas.case import CaseFileForAssignmentRead, CaseInfoRead
from app.core.config import settings
from app.services.ai_client_service import AiWorkflowService
from app.services.storage_service import StorageService


class AssignmentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.assignment_repository = AssignmentRepository(db)
        self.case_repository = CaseRepository(db)
        self.lookup_repository = LookupRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.diagnostic_repository = DiagnosticRepository(db)
        self.storage_service = StorageService(db)

    def list_for_expert(self, user: User) -> list[AssignmentRead]:
        return [self._assignment_read(assignment, user, include_download_urls=False) for assignment in self.assignment_repository.list_for_user(user.id)]

    def get_for_expert(self, assignment_id: UUID, user: User) -> AssignmentRead:
        assignment = self.assignment_repository.get(assignment_id)
        if assignment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        if not can_read_assignment(user, assignment.user_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assignment is not assigned to this user")
        return self._assignment_read(assignment, user, include_download_urls=True)

    def create_assignment(self, payload: AssignmentCreate, user: User) -> AssignmentRead:
        if payload.study_arm not in {"MANUAL_ONLY", "AI_ASSISTED"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Study arm must be MANUAL_ONLY or AI_ASSISTED")
        target_case = self.case_repository.get(payload.case_id)
        if target_case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        target_user = self.db.get(User, payload.user_id)
        if target_user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned user not found")

        status_row = self.lookup_repository.assignment_status_by_code("ASSIGNED")
        study_arm = self.lookup_repository.study_arm_by_code(payload.study_arm)
        if status_row is None or study_arm is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid assignment lookup")

        assignment = Assignment(
            case_id=payload.case_id,
            user_id=payload.user_id,
            study_arm_id=study_arm.id,
            status_id=status_row.id,
            ai_run_id=payload.ai_run_id,
            assigned_by=user.id,
            assignment_batch_code=payload.assignment_batch_code,
            case_order_index=payload.case_order_index,
            blinded_to_ai=payload.study_arm == "MANUAL_ONLY",
            blinded_to_ground_truth=True,
            due_at=payload.due_at,
        )
        self.assignment_repository.create(assignment)
        self.db.commit()
        created = self.assignment_repository.get(assignment.id)
        if created is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Assignment creation failed")
        return self._assignment_read(created, user, include_download_urls=False)

    def _assignment_read(self, assignment: Assignment, current_user: User, *, include_download_urls: bool) -> AssignmentRead:
        case = assignment.case
        input_files = self._original_viewer_files(case.files)
        draft = self.segmentation_repository.latest_for_assignment(assignment.id, is_final=False)
        final = self.segmentation_repository.latest_for_assignment(assignment.id, is_final=True)
        review = self.diagnostic_repository.final_for_assignment(assignment.id)
        metric_result = self._metric_result_for_assignment(assignment)
        ai_result = None
        if current_user.role.code == "AI_POWERED_EXPERT" and assignment.study_arm.ai_visible:
            ai_result = AiWorkflowService(self.db).get_ai_result_for_assignment(assignment, current_user)
        metadata = assignment.metadata_json or {}
        slice_indices = metadata.get("annotation_slice_indices")
        if not isinstance(slice_indices, list) or not slice_indices:
            if "annotation_slice_start" in metadata and "annotation_slice_end" in metadata:
                slice_indices = list(range(
                    int(metadata.get("annotation_slice_start") or settings.ANNOTATION_SLICE_START),
                    int(metadata.get("annotation_slice_end") or settings.ANNOTATION_SLICE_END) + 1,
                ))
            else:
                slice_indices = settings.ANNOTATION_SLICE_INDICES
        return AssignmentRead(
            assignment_id=str(assignment.id),
            case_id=case.case_code,
            expert_user_id=str(assignment.user_id),
            anonymized_patient_id=case.patient_anonymized_id,
            status=assignment.status.code,
            assigned_date=assignment.assigned_at,
            available_modalities=[case_file.modality_type.code for case_file in input_files],
            files=[
                CaseFileForAssignmentRead(
                    file_id=str(case_file.storage_object_id),
                    modality=case_file.modality_type.code,
                    object_key=case_file.storage_object.object_key,
                    file_name=case_file.storage_object.original_filename,
                    download_url=(
                        self.storage_service.get_presigned_download_url(case_file.storage_object.object_key)
                        if include_download_urls
                        else None
                    ),
                )
                for case_file in input_files
            ],
            case_info=CaseInfoRead(
                case_id=case.case_code,
                anonymized_patient_id=case.patient_anonymized_id,
                dataset_source=case.dataset_source,
                notes=case.notes,
            ),
            draft_segmentation_object_key=draft.storage_object.object_key if draft else None,
            draft_segmentation_file_id=str(draft.storage_object_id) if draft else None,
            draft_segmentation_download_url=(
                self.storage_service.get_presigned_download_url(draft.storage_object.object_key)
                if include_download_urls and draft
                else None
            ),
            final_segmentation_object_key=final.storage_object.object_key if final else None,
            final_segmentation_file_id=str(final.storage_object_id) if final else None,
            final_segmentation_download_url=(
                self.storage_service.get_presigned_download_url(final.storage_object.object_key)
                if include_download_urls and final
                else None
            ),
            started_at=assignment.started_at,
            submitted_at=assignment.submitted_at,
            expert_session_id=metadata.get("expert_session_id"),
            expert_session_name=metadata.get("expert_session_name"),
            annotation_slice_start=int(metadata.get("annotation_slice_start") or settings.ANNOTATION_SLICE_START),
            annotation_slice_end=int(metadata.get("annotation_slice_end") or settings.ANNOTATION_SLICE_END),
            annotation_slice_indices=[int(value) for value in slice_indices],
            read_only=assignment.status.code in {"SUBMITTED", "APPROVED", "COMPLETED"},
            expert_final_tumor_type_id=review.expert_final_tumor_type_id if review else None,
            expert_final_grade_id=review.expert_final_grade_id if review else None,
            expert_notes=review.notes if review else None,
            metrics=metric_result,
            ai_result=ai_result,
        )

    @staticmethod
    def _original_viewer_files(case_files) -> list:
        exact_filenames = {
            "FLAIR": "brain_flair.nii.gz",
            "T1CE": "brain_t1ce.nii.gz",
        }
        selected = {}
        for case_file in case_files:
            if case_file.storage_object.is_deleted:
                continue
            modality = case_file.modality_type.code
            expected_filename = exact_filenames.get(modality)
            if not expected_filename:
                continue
            filename = case_file.storage_object.original_filename or case_file.storage_object.object_key.rsplit("/", 1)[-1]
            basename = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
            if basename == expected_filename:
                selected[modality] = case_file
        return [selected[modality] for modality in ("FLAIR", "T1CE") if modality in selected]

    def _metric_result_for_assignment(self, assignment: Assignment):
        segmentation = self.db.scalar(
            select(SegmentationMetric)
            .where(SegmentationMetric.assignment_id == assignment.id)
            .order_by(SegmentationMetric.calculated_at.desc())
            .limit(1)
        )
        diagnostic = self.db.scalar(
            select(DiagnosticMetric)
            .where(DiagnosticMetric.assignment_id == assignment.id)
            .order_by(DiagnosticMetric.calculated_at.desc())
            .limit(1)
        )
        time_metric = self.db.scalar(
            select(TimeEfficiencyMetric)
            .where(TimeEfficiencyMetric.assignment_id == assignment.id)
            .order_by(TimeEfficiencyMetric.calculated_at.desc())
            .limit(1)
        )
        if segmentation is None and diagnostic is None and time_metric is None:
            return None
        from app.schemas.metrics import MetricResultRead

        segmentation_metadata = segmentation.metadata_json if segmentation else {}
        time_metadata = time_metric.metadata_json if time_metric else {}
        avg_time_per_slice = time_metadata.get("average_time_per_slice_seconds") if isinstance(time_metadata, dict) else None
        return MetricResultRead(
            assignment_id=str(assignment.id),
            dice_score=float(segmentation.dice_score) if segmentation and segmentation.dice_score is not None else None,
            iou_score=float(segmentation.iou_score) if segmentation and segmentation.iou_score is not None else None,
            precision_score=float(segmentation.precision_score) if segmentation and segmentation.precision_score is not None else None,
            recall_score=float(segmentation.recall_score) if segmentation and segmentation.recall_score is not None else None,
            volume_difference=float(segmentation.volume_difference_ml) if segmentation and segmentation.volume_difference_ml is not None else None,
            classification_correct=diagnostic.classification_correct if diagnostic else None,
            grade_correct=diagnostic.grading_correct if diagnostic else None,
            grade_absolute_error=diagnostic.grade_absolute_error if diagnostic else None,
            total_time_seconds=float(time_metric.total_elapsed_seconds) if time_metric and time_metric.total_elapsed_seconds is not None else None,
            average_time_per_slice_seconds=float(avg_time_per_slice) if avg_time_per_slice is not None else None,
            per_slice_dice=segmentation_metadata.get("per_slice_dice", []) if isinstance(segmentation_metadata, dict) else [],
            segmentation_metric_id=segmentation.id if segmentation else None,
            diagnostic_metric_id=diagnostic.id if diagnostic else None,
        )
