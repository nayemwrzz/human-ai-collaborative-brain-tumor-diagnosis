from decimal import Decimal
import tempfile
import os
from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException, status
import nibabel as nib
import numpy as np
from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import can_read_assignment
from app.models.annotation import AnnotationSession
from app.models.assignment import Assignment
from app.models.ai import AiDiagnosticOutput, AiRun
from app.models.diagnostic import DiagnosticReview
from app.models.lookup import WhoGrade
from app.models.metrics import DiagnosticMetric, ExperimentResult, SegmentationMetric, TimeEfficiencyMetric
from app.models.segmentation import SegmentationVersion
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.diagnostic_repository import DiagnosticRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.schemas.metrics import ExpertSummaryRead, MetricResultRead
from app.services.minio_service import MinioService


def dice_score(pred_mask_path: str, gt_mask_path: str) -> float:
    # Kept for external callers; MetricsService calculates real values from MinIO.
    void = (pred_mask_path, gt_mask_path)
    if settings.APP_ENV != "development":
        raise NotImplementedError("Use MetricsService.calculate_assignment_metrics")
    return 0.0


def iou_score(pred_mask_path: str, gt_mask_path: str) -> float:
    # TODO: implement real NIfTI metric calculation using nibabel/numpy/scipy.
    if settings.APP_ENV != "development":
        raise NotImplementedError("Real NIfTI IoU calculation is not implemented")
    return 0.73


def volume_difference(pred_mask_path: str, gt_mask_path: str) -> float:
    # TODO: implement real NIfTI metric calculation using nibabel/numpy/scipy.
    if settings.APP_ENV != "development":
        raise NotImplementedError("Real NIfTI volume comparison is not implemented")
    return 4.7


def classification_correct(predicted_tumor_type_id: int | None, reference_tumor_type_id: int | None) -> bool | None:
    if predicted_tumor_type_id is None or reference_tumor_type_id is None:
        return None
    return predicted_tumor_type_id == reference_tumor_type_id


def grade_correct(predicted_grade_id: int | None, reference_grade_id: int | None) -> bool | None:
    if predicted_grade_id is None or reference_grade_id is None:
        return None
    return predicted_grade_id == reference_grade_id


def grade_absolute_error(predicted_grade_numeric: int | None, reference_grade_numeric: int | None) -> int | None:
    if predicted_grade_numeric is None or reference_grade_numeric is None:
        return None
    return abs(predicted_grade_numeric - reference_grade_numeric)


class MetricsService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.assignment_repository = AssignmentRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.diagnostic_repository = DiagnosticRepository(db)
        self.metrics_repository = MetricsRepository(db)
        self.minio = MinioService()

    def calculate_for_assignment(self, assignment_id: UUID, user: User) -> MetricResultRead:
        assignment = self.assignment_repository.get(assignment_id)
        if assignment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        if not can_read_assignment(user, assignment.user_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Metric access denied")
        result = self.calculate_assignment_metrics(assignment_id, commit=True)
        if result is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No final annotation found for assignment")
        return result

    def calculate_assignment_metrics(self, assignment_id: UUID, commit: bool = True) -> MetricResultRead | None:
        assignment = self.assignment_repository.get(assignment_id)
        if assignment is None:
            return None
        final_segmentation = self.segmentation_repository.latest_for_assignment(assignment_id, is_final=True)
        review = self.diagnostic_repository.final_for_assignment(assignment_id)
        if final_segmentation is None or review is None:
            return None

        reference_segmentation = self.segmentation_repository.active_reference_for_case(assignment.case_id)
        segmentation_metric: SegmentationMetric | None = None
        if reference_segmentation is not None:
            metadata = assignment.metadata_json or {}
            slice_indices = self._slice_indices_from_metadata(metadata)
            values = self._calculate_segmentation_values(
                final_segmentation.storage_object.object_key,
                reference_segmentation.storage_object.object_key,
                slice_indices=slice_indices,
            )
            segmentation_metric = self.metrics_repository.add_segmentation_metric(
                SegmentationMetric(
                    case_id=assignment.case_id,
                    assignment_id=assignment.id,
                    user_id=assignment.user_id,
                    study_arm_id=assignment.study_arm_id,
                    predicted_segmentation_id=final_segmentation.id,
                    reference_segmentation_id=reference_segmentation.id,
                    label_value=1,
                    label_name="tumor",
                    dice_score=Decimal(str(values["dice_score"])),
                    iou_score=Decimal(str(values["iou_score"])),
                    sensitivity=Decimal(str(values["recall_score"])),
                    precision_score=Decimal(str(values["precision_score"])),
                    recall_score=Decimal(str(values["recall_score"])),
                    f1_score=Decimal(str(values["dice_score"])),
                    volume_predicted_ml=Decimal(str(values["volume_predicted_ml"])),
                    volume_reference_ml=Decimal(str(values["volume_reference_ml"])),
                    volume_difference_ml=Decimal(str(values["volume_difference_ml"])),
                    volume_difference_percent=Decimal(str(values["volume_difference_percent"])),
                    false_positive_voxels=values["false_positive_voxels"],
                    false_negative_voxels=values["false_negative_voxels"],
                    true_positive_voxels=values["true_positive_voxels"],
                    true_negative_voxels=values["true_negative_voxels"],
                    calculation_version="nibabel-v1",
                    metadata_json={
                        "metric_source": "AI_ASSISTED_REVIEWED" if assignment.ai_run_id else "HUMAN_MANUAL",
                        "ai_run_id": str(assignment.ai_run_id) if assignment.ai_run_id else None,
                        "shape": values["shape"],
                        "metric_slice_start": min(slice_indices),
                        "metric_slice_end": max(slice_indices),
                        "metric_slice_indices": slice_indices,
                        "metric_scope": "selected_explicit_slices_only",
                        "per_slice_dice": values["per_slice_dice"],
                        "expert_session_id": metadata.get("expert_session_id"),
                        "expert_session_name": metadata.get("expert_session_name"),
                    },
                )
            )

        predicted_grade = self.db.get(WhoGrade, review.expert_final_grade_id)
        reference_grade = self.db.get(WhoGrade, assignment.case.ground_truth_grade_id) if assignment.case.ground_truth_grade_id else None
        assignment_metadata = assignment.metadata_json or {}
        diagnostic_metric = self.metrics_repository.add_diagnostic_metric(
            DiagnosticMetric(
                case_id=assignment.case_id,
                assignment_id=assignment.id,
                user_id=assignment.user_id,
                study_arm_id=assignment.study_arm_id,
                diagnostic_review_id=review.id,
                predicted_tumor_type_id=review.expert_final_tumor_type_id,
                reference_tumor_type_id=assignment.case.ground_truth_tumor_type_id,
                classification_correct=classification_correct(
                    review.expert_final_tumor_type_id,
                    assignment.case.ground_truth_tumor_type_id,
                ),
                predicted_grade_id=review.expert_final_grade_id,
                reference_grade_id=assignment.case.ground_truth_grade_id,
                grading_correct=grade_correct(review.expert_final_grade_id, assignment.case.ground_truth_grade_id),
                grade_absolute_error=grade_absolute_error(
                    predicted_grade.numeric_grade if predicted_grade else None,
                    reference_grade.numeric_grade if reference_grade else None,
                ),
                calculation_version="dev-v1",
                metadata_json={
                    "metric_source": "AI_ASSISTED_REVIEWED" if assignment.ai_run_id else "HUMAN_MANUAL",
                    "ai_run_id": str(assignment.ai_run_id) if assignment.ai_run_id else None,
                    "expert_session_id": assignment_metadata.get("expert_session_id"),
                    "expert_session_name": assignment_metadata.get("expert_session_name"),
                },
            )
        )

        session = self.db.scalar(
            select(AnnotationSession)
            .where(AnnotationSession.assignment_id == assignment.id, AnnotationSession.user_id == assignment.user_id)
            .order_by(AnnotationSession.session_number.desc())
            .limit(1)
        )
        counts = (session.metadata_json or {}).get("interaction_counts", {}) if session else {}
        slice_count = len(self._slice_indices_from_metadata(assignment_metadata))
        total_elapsed = float(session.total_elapsed_seconds) if session and session.total_elapsed_seconds is not None else None
        average_time_per_slice = total_elapsed / slice_count if total_elapsed is not None and slice_count else None
        time_metric = self.metrics_repository.add_time_metric(
            TimeEfficiencyMetric(
                case_id=assignment.case_id,
                assignment_id=assignment.id,
                user_id=assignment.user_id,
                study_arm_id=assignment.study_arm_id,
                total_elapsed_seconds=session.total_elapsed_seconds if session else None,
                total_active_seconds=session.total_active_seconds if session else None,
                total_idle_seconds=session.total_idle_seconds if session else None,
                total_interaction_events=sum(int(value or 0) for value in counts.values()) if counts else None,
                brush_draw_count=counts.get("brush_draw_count"),
                erase_count=counts.get("erase_count"),
                undo_count=counts.get("undo_count"),
                redo_count=counts.get("redo_count"),
                save_count=counts.get("save_count"),
                metadata_json={
                    "slice_navigation_count": counts.get("slice_navigation_count"),
                    "average_time_per_slice_seconds": average_time_per_slice,
                    "annotation_slice_count": slice_count,
                    "expert_session_id": assignment_metadata.get("expert_session_id"),
                    "expert_session_name": assignment_metadata.get("expert_session_name"),
                },
                segmentation_versions_count=final_segmentation.version_number,
            )
        )

        self.metrics_repository.add_experiment_result(
            ExperimentResult(
                case_id=assignment.case_id,
                assignment_id=assignment.id,
                user_id=assignment.user_id,
                study_arm_id=assignment.study_arm_id,
                ai_run_id=assignment.ai_run_id,
                final_segmentation_id=final_segmentation.id,
                diagnostic_review_id=review.id,
                segmentation_metric_id=segmentation_metric.id if segmentation_metric else None,
                diagnostic_metric_id=diagnostic_metric.id,
                time_metric_id=time_metric.id,
                metadata_json={
                    "expert_session_id": assignment_metadata.get("expert_session_id"),
                    "expert_session_name": assignment_metadata.get("expert_session_name"),
                },
            )
        )
        if commit:
            self.db.commit()
        return MetricResultRead(
            assignment_id=str(assignment.id),
            dice_score=float(segmentation_metric.dice_score) if segmentation_metric and segmentation_metric.dice_score is not None else None,
            iou_score=float(segmentation_metric.iou_score) if segmentation_metric and segmentation_metric.iou_score is not None else None,
            precision_score=float(segmentation_metric.precision_score) if segmentation_metric and segmentation_metric.precision_score is not None else None,
            recall_score=float(segmentation_metric.recall_score) if segmentation_metric and segmentation_metric.recall_score is not None else None,
            volume_difference=float(segmentation_metric.volume_difference_ml) if segmentation_metric and segmentation_metric.volume_difference_ml is not None else None,
            classification_correct=diagnostic_metric.classification_correct,
            grade_correct=diagnostic_metric.grading_correct,
            grade_absolute_error=diagnostic_metric.grade_absolute_error,
            total_time_seconds=total_elapsed,
            average_time_per_slice_seconds=average_time_per_slice,
            per_slice_dice=values["per_slice_dice"] if segmentation_metric else [],
            segmentation_metric_id=segmentation_metric.id if segmentation_metric else None,
            diagnostic_metric_id=diagnostic_metric.id,
        )

    def calculate_ai_only_metrics(
        self,
        *,
        assignment: Assignment,
        ai_run: AiRun,
        ai_segmentation: SegmentationVersion,
        ai_diagnostic: AiDiagnosticOutput | None,
        slice_indices: Sequence[int],
        commit: bool = True,
    ) -> MetricResultRead:
        reference_segmentation = self.segmentation_repository.active_reference_for_case(assignment.case_id)
        segmentation_metric: SegmentationMetric | None = None
        values: dict | None = None
        metadata = assignment.metadata_json or {}

        if reference_segmentation is not None:
            values = self._calculate_segmentation_values(
                ai_segmentation.storage_object.object_key,
                reference_segmentation.storage_object.object_key,
                slice_indices=slice_indices,
            )
            segmentation_metric = self.metrics_repository.add_segmentation_metric(
                SegmentationMetric(
                    case_id=assignment.case_id,
                    assignment_id=assignment.id,
                    user_id=assignment.user_id,
                    study_arm_id=assignment.study_arm_id,
                    predicted_segmentation_id=ai_segmentation.id,
                    reference_segmentation_id=reference_segmentation.id,
                    label_value=1,
                    label_name="tumor",
                    dice_score=Decimal(str(values["dice_score"])),
                    iou_score=Decimal(str(values["iou_score"])),
                    sensitivity=Decimal(str(values["recall_score"])),
                    precision_score=Decimal(str(values["precision_score"])),
                    recall_score=Decimal(str(values["recall_score"])),
                    f1_score=Decimal(str(values["dice_score"])),
                    volume_predicted_ml=Decimal(str(values["volume_predicted_ml"])),
                    volume_reference_ml=Decimal(str(values["volume_reference_ml"])),
                    volume_difference_ml=Decimal(str(values["volume_difference_ml"])),
                    volume_difference_percent=Decimal(str(values["volume_difference_percent"])),
                    false_positive_voxels=values["false_positive_voxels"],
                    false_negative_voxels=values["false_negative_voxels"],
                    true_positive_voxels=values["true_positive_voxels"],
                    true_negative_voxels=values["true_negative_voxels"],
                    calculation_version="nibabel-v1",
                    metadata_json={
                        "metric_source": "AI_ONLY",
                        "ai_run_id": str(ai_run.id),
                        "shape": values["shape"],
                        "affine_compatible": values["affine_compatible"],
                        "metric_slice_start": min(slice_indices),
                        "metric_slice_end": max(slice_indices),
                        "metric_slice_indices": list(slice_indices),
                        "metric_scope": "selected_explicit_slices_only",
                        "per_slice_dice": values["per_slice_dice"],
                        "expert_session_id": metadata.get("expert_session_id"),
                        "expert_session_name": metadata.get("expert_session_name"),
                    },
                )
            )

        predicted_grade = self.db.get(WhoGrade, ai_diagnostic.predicted_grade_id) if ai_diagnostic else None
        reference_grade = self.db.get(WhoGrade, assignment.case.ground_truth_grade_id) if assignment.case.ground_truth_grade_id else None
        diagnostic_metric = self.metrics_repository.add_diagnostic_metric(
            DiagnosticMetric(
                case_id=assignment.case_id,
                assignment_id=assignment.id,
                user_id=assignment.user_id,
                study_arm_id=assignment.study_arm_id,
                ai_run_id=ai_run.id,
                predicted_tumor_type_id=ai_diagnostic.predicted_tumor_type_id if ai_diagnostic else None,
                reference_tumor_type_id=assignment.case.ground_truth_tumor_type_id,
                classification_correct=classification_correct(
                    ai_diagnostic.predicted_tumor_type_id if ai_diagnostic else None,
                    assignment.case.ground_truth_tumor_type_id,
                ),
                predicted_grade_id=ai_diagnostic.predicted_grade_id if ai_diagnostic else None,
                reference_grade_id=assignment.case.ground_truth_grade_id,
                grading_correct=grade_correct(ai_diagnostic.predicted_grade_id if ai_diagnostic else None, assignment.case.ground_truth_grade_id),
                grade_absolute_error=grade_absolute_error(
                    predicted_grade.numeric_grade if predicted_grade else None,
                    reference_grade.numeric_grade if reference_grade else None,
                ),
                calculation_version="dev-v1",
                metadata_json={
                    "metric_source": "AI_ONLY",
                    "ai_run_id": str(ai_run.id),
                    "expert_session_id": metadata.get("expert_session_id"),
                    "expert_session_name": metadata.get("expert_session_name"),
                },
            )
        )
        if commit:
            self.db.commit()
        return MetricResultRead(
            assignment_id=str(assignment.id),
            dice_score=float(segmentation_metric.dice_score) if segmentation_metric and segmentation_metric.dice_score is not None else None,
            iou_score=float(segmentation_metric.iou_score) if segmentation_metric and segmentation_metric.iou_score is not None else None,
            precision_score=float(segmentation_metric.precision_score) if segmentation_metric and segmentation_metric.precision_score is not None else None,
            recall_score=float(segmentation_metric.recall_score) if segmentation_metric and segmentation_metric.recall_score is not None else None,
            volume_difference=float(segmentation_metric.volume_difference_ml) if segmentation_metric and segmentation_metric.volume_difference_ml is not None else None,
            classification_correct=diagnostic_metric.classification_correct,
            grade_correct=diagnostic_metric.grading_correct,
            grade_absolute_error=diagnostic_metric.grade_absolute_error,
            total_time_seconds=float(ai_run.total_processing_time_seconds) if ai_run.total_processing_time_seconds is not None else None,
            average_time_per_slice_seconds=None,
            per_slice_dice=values["per_slice_dice"] if values else [],
            segmentation_metric_id=segmentation_metric.id if segmentation_metric else None,
            diagnostic_metric_id=diagnostic_metric.id,
        )

    @staticmethod
    def _slice_indices_from_metadata(metadata: dict) -> list[int]:
        raw = metadata.get("annotation_slice_indices")
        if isinstance(raw, list) and raw:
            return sorted({int(value) for value in raw})
        if "annotation_slice_start" in metadata and "annotation_slice_end" in metadata:
            return list(range(
                int(metadata.get("annotation_slice_start") or settings.ANNOTATION_SLICE_START),
                int(metadata.get("annotation_slice_end") or settings.ANNOTATION_SLICE_END) + 1,
            ))
        return list(settings.ANNOTATION_SLICE_INDICES)

    def _calculate_segmentation_values(self, pred_key: str, ref_key: str, *, slice_indices: Sequence[int]) -> dict:
        pred_img = self._load_nifti_from_minio(pred_key)
        ref_img = self._load_nifti_from_minio(ref_key)
        if pred_img.shape[:3] != ref_img.shape[:3]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Segmentation shape mismatch: predicted {pred_img.shape[:3]} vs reference {ref_img.shape[:3]}",
            )
        pred_affine = np.asarray(pred_img.affine)
        ref_affine = np.asarray(ref_img.affine)
        affine_compatible = bool(np.allclose(pred_affine, ref_affine, atol=1e-3))
        depth = int(pred_img.shape[2])
        indices = sorted({int(value) for value in slice_indices})
        if not indices or any(index < 0 or index >= depth for index in indices):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Metric slice indices are outside mask depth")
        pred_full = pred_img.get_fdata() > 0
        ref_full = ref_img.get_fdata() > 0
        per_slice_dice = []
        for index in indices:
            pred_slice = np.asarray(pred_full[:, :, index])
            ref_slice = np.asarray(ref_full[:, :, index])
            expert_positive = int(pred_slice.sum())
            reference_positive = int(ref_slice.sum())
            slice_tp = int(np.logical_and(pred_slice, ref_slice).sum())
            slice_fp = int(np.logical_and(pred_slice, ~ref_slice).sum())
            slice_fn = int(np.logical_and(~pred_slice, ref_slice).sum())
            both_empty = expert_positive == 0 and reference_positive == 0
            slice_dice = 1.0 if both_empty else (2 * slice_tp / (2 * slice_tp + slice_fp + slice_fn)) if (2 * slice_tp + slice_fp + slice_fn) else 0.0
            per_slice_dice.append(
                {
                    "slice_index": index,
                    "dice_score": slice_dice,
                    "both_empty": both_empty,
                    "expert_positive_voxels": expert_positive,
                    "ground_truth_positive_voxels": reference_positive,
                }
            )
        pred = np.asarray(pred_full[:, :, indices])
        ref = np.asarray(ref_full[:, :, indices])
        tp = int(np.logical_and(pred, ref).sum())
        fp = int(np.logical_and(pred, ~ref).sum())
        fn = int(np.logical_and(~pred, ref).sum())
        tn = int(np.logical_and(~pred, ~ref).sum())
        dice = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 1.0
        iou = (tp / (tp + fp + fn)) if (tp + fp + fn) else 1.0
        precision = (tp / (tp + fp)) if (tp + fp) else 1.0
        recall = (tp / (tp + fn)) if (tp + fn) else 1.0
        voxel_volume_ml = abs(float(np.prod(pred_img.header.get_zooms()[:3]))) / 1000.0
        pred_volume = int(pred.sum()) * voxel_volume_ml
        ref_volume = int(ref.sum()) * voxel_volume_ml
        diff = pred_volume - ref_volume
        diff_percent = (diff / ref_volume * 100.0) if ref_volume else 0.0
        return {
            "dice_score": dice,
            "iou_score": iou,
            "precision_score": precision,
            "recall_score": recall,
            "volume_predicted_ml": pred_volume,
            "volume_reference_ml": ref_volume,
            "volume_difference_ml": diff,
            "volume_difference_percent": diff_percent,
            "false_positive_voxels": fp,
            "false_negative_voxels": fn,
            "true_positive_voxels": tp,
            "true_negative_voxels": tn,
            "shape": list(pred_img.shape[:3]),
            "affine_compatible": affine_compatible,
            "per_slice_dice": per_slice_dice,
        }

    def _load_nifti_from_minio(self, object_key: str) -> nib.Nifti1Image:
        data = self.minio.download_file(object_key)
        suffix = ".nii.gz" if object_key.lower().endswith(".nii.gz") else ".nii"
        fd, path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        try:
            with open(path, "wb") as tmp:
                tmp.write(data)
            image = nib.load(path)
            array = np.asanyarray(image.dataobj).copy()
            return nib.Nifti1Image(array, image.affine.copy(), header=image.header.copy())
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def get_expert_summary(self, user_id: UUID, current_user: User) -> ExpertSummaryRead:
        if current_user.role.code not in {"ADMIN", "RESEARCHER"} and current_user.id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Summary access denied")

        submitted_count = self.db.scalar(
            select(func.count()).select_from(Assignment).join(Assignment.status).where(
                Assignment.user_id == user_id,
                Assignment.status.has(code="SUBMITTED"),
            )
        ) or 0
        avg_dice = self.db.scalar(select(func.avg(SegmentationMetric.dice_score)).where(SegmentationMetric.user_id == user_id))
        classification_accuracy = self.db.scalar(
            select(func.avg(cast(DiagnosticMetric.classification_correct, Numeric))).where(DiagnosticMetric.user_id == user_id)
        )
        grade_accuracy = self.db.scalar(
            select(func.avg(cast(DiagnosticMetric.grading_correct, Numeric))).where(DiagnosticMetric.user_id == user_id)
        )
        average_total_time = self.db.scalar(
            select(func.avg(TimeEfficiencyMetric.total_elapsed_seconds)).where(TimeEfficiencyMetric.user_id == user_id)
        )
        average_brush = self.db.scalar(
            select(func.avg(TimeEfficiencyMetric.brush_draw_count)).where(TimeEfficiencyMetric.user_id == user_id)
        )
        average_erase = self.db.scalar(
            select(func.avg(TimeEfficiencyMetric.erase_count)).where(TimeEfficiencyMetric.user_id == user_id)
        )
        return ExpertSummaryRead(
            user_id=str(user_id),
            total_submitted_assignments=int(submitted_count),
            average_dice_score=float(avg_dice) if avg_dice is not None else None,
            classification_accuracy=float(classification_accuracy) if classification_accuracy is not None else None,
            grade_accuracy=float(grade_accuracy) if grade_accuracy is not None else None,
            average_total_time=float(average_total_time) if average_total_time is not None else None,
            average_brush_count=float(average_brush) if average_brush is not None else None,
            average_erase_count=float(average_erase) if average_erase is not None else None,
        )
