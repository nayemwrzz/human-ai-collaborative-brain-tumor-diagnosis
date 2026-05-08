import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.assignment import Assignment
from app.models.case import Case, CaseFile
from app.models.metrics import DiagnosticMetric, SegmentationMetric, TimeEfficiencyMetric
from app.models.segmentation import SegmentationVersion
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.case_repository import CaseRepository
from app.repositories.lookup_repository import LookupRepository
from app.schemas.expert_session import (
    ExpertQueueCaseRead,
    ExpertSessionCaseRead,
    ExpertSessionDetailRead,
    ExpertSessionRead,
    ExpertSessionSummaryRead,
    ExpertSessionStartRequest,
)


class ExpertSessionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.case_repository = CaseRepository(db)
        self.assignment_repository = AssignmentRepository(db)
        self.lookup_repository = LookupRepository(db)

    def available_cases(self, user: User) -> list[ExpertQueueCaseRead]:
        cases = list(
            self.db.scalars(
                select(Case)
                .options(
                    selectinload(Case.files).selectinload(CaseFile.modality_type),
                    selectinload(Case.files).selectinload(CaseFile.storage_object),
                )
                .where(Case.deleted_at.is_(None))
            )
        )
        ready_cases = [self._queue_case_read(case, user) for case in cases if self._is_case_ready(case)]
        return sorted(ready_cases, key=lambda case: self._natural_case_sort_key(case.case_code))

    def start_session(self, payload: ExpertSessionStartRequest, user: User) -> ExpertSessionRead:
        if not payload.case_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select at least one case")
        slice_indices = self._slice_indices_from_request(payload)
        slice_start = min(slice_indices)
        slice_end = max(slice_indices)

        study_arm_code = "AI_ASSISTED" if user.role.code == "AI_POWERED_EXPERT" else "MANUAL_ONLY"
        study_arm = self.lookup_repository.study_arm_by_code(study_arm_code)
        assigned = self.lookup_repository.assignment_status_by_code("ASSIGNED")
        case_assigned = self.lookup_repository.case_status_by_code("ASSIGNED")
        if study_arm is None or assigned is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Required lookup missing")

        session_id = uuid4()
        started_at = datetime.now(timezone.utc)
        session_name = payload.session_name.strip()
        if not session_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session name is required")
        if self._session_name_exists(user.id, session_name):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A session with this name already exists. Please choose a different name.",
            )

        created: list[Assignment] = []
        for order_index, case_id in enumerate(payload.case_ids, start=1):
            case = self.case_repository.get(case_id)
            if case is None or not self._is_case_ready(case):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Case {case_id} is not ready")
            existing = self._active_assignment_for_user_case(user.id, case.id, study_arm.id)
            assignment = existing or Assignment(
                case_id=case.id,
                user_id=user.id,
                study_arm_id=study_arm.id,
                status_id=assigned.id,
                assigned_by=user.id,
                blinded_to_ai=study_arm_code == "MANUAL_ONLY",
                blinded_to_ground_truth=True,
            )
            assignment.metadata_json = {
                **(assignment.metadata_json or {}),
                "expert_session_id": str(session_id),
                "expert_session_name": session_name,
                "session_order_index": order_index,
                "annotation_slice_start": slice_start,
                "annotation_slice_end": slice_end,
                "annotation_slice_indices": slice_indices,
                "session_started_at": started_at.isoformat(),
            }
            if case_assigned is not None:
                case.status_id = case_assigned.id
            if existing is None:
                self.db.add(assignment)
            created.append(assignment)

        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="One or more cases are already claimed in an active assignment") from exc

        assignments = self._assignments_for_session(session_id, user)
        return self._session_read(session_id, session_name, study_arm_code, slice_start, slice_end, slice_indices, started_at, assignments)

    def list_sessions(self, user: User) -> list[ExpertSessionSummaryRead]:
        session_ids = list(
            self.db.scalars(
                select(Assignment.metadata_json["expert_session_id"].astext)
                .where(
                    Assignment.user_id == user.id,
                    Assignment.metadata_json["expert_session_id"].astext.is_not(None),
                    Assignment.cancelled_at.is_(None),
                )
                .distinct()
            )
        )
        summaries: list[ExpertSessionSummaryRead] = []
        for raw_id in session_ids:
            try:
                summaries.append(self.calculate_session_summary(UUID(str(raw_id)), user))
            except ValueError:
                continue
        return sorted(summaries, key=lambda item: item.started_at, reverse=True)

    def get_session(self, session_id: UUID, user: User) -> ExpertSessionDetailRead:
        assignments = self._assignments_for_session(session_id, user)
        if not assignments:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        metadata = assignments[0].metadata_json or {}
        session = self._session_read(
            session_id,
            str(metadata.get("expert_session_name") or "Annotation Session"),
            assignments[0].study_arm.code,
            int(metadata.get("annotation_slice_start") or settings.ANNOTATION_SLICE_START),
            int(metadata.get("annotation_slice_end") or settings.ANNOTATION_SLICE_END),
            self._slice_indices_from_metadata(metadata),
            assignments[0].assigned_at,
            assignments,
        )
        return ExpertSessionDetailRead(**session.model_dump(), summary=self.calculate_session_summary(session_id, user))

    def finish_session(self, session_id: UUID, user: User) -> ExpertSessionSummaryRead:
        assignments = self._assignments_for_session(session_id, user)
        if not assignments:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        not_submitted = [assignment.case.case_code for assignment in assignments if assignment.status.code not in {"SUBMITTED", "APPROVED"}]
        if not_submitted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Submit all cases before finishing the session. Pending cases: {', '.join(not_submitted)}",
            )
        finished_at = datetime.now(timezone.utc)
        for assignment in assignments:
            assignment.metadata_json = {
                **(assignment.metadata_json or {}),
                "expert_session_finished_at": finished_at.isoformat(),
            }
        self.db.commit()
        return self.calculate_session_summary(session_id, user)

    def delete_session(self, session_id: UUID, user: User) -> None:
        assignments = self._assignments_for_session(session_id, user)
        if not assignments:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        cancelled_status = self.lookup_repository.assignment_status_by_code("CANCELLED")
        if cancelled_status is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Assignment status lookup missing")
        cancelled_at = datetime.now(timezone.utc)
        for assignment in assignments:
            assignment.status_id = cancelled_status.id
            assignment.cancelled_at = cancelled_at
            assignment.cancellation_reason = "Deleted by expert from session list"
            assignment.metadata_json = {
                **(assignment.metadata_json or {}),
                "expert_session_deleted_at": cancelled_at.isoformat(),
            }
        self.db.commit()

    def calculate_session_summary(self, session_id: UUID, user: User) -> ExpertSessionSummaryRead:
        assignments = self._assignments_for_session(session_id, user)
        if not assignments:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        first = assignments[0]
        metadata = first.metadata_json or {}
        total_cases = len(assignments)
        submitted_cases = sum(1 for assignment in assignments if assignment.status.code in {"SUBMITTED", "APPROVED"})
        dice_values: list[float] = []
        iou_values: list[float] = []
        precision_values: list[float] = []
        recall_values: list[float] = []
        class_values: list[bool] = []
        grade_values: list[bool] = []
        grade_errors: list[int] = []
        time_values: list[float] = []
        time_per_slice_values: list[float] = []
        ai_dice_values: list[float] = []
        reviewed_dice_values: list[float] = []
        dice_improvement_values: list[float] = []
        ai_iou_values: list[float] = []
        reviewed_iou_values: list[float] = []
        iou_improvement_values: list[float] = []
        ai_class_values: list[bool] = []
        ai_grade_values: list[bool] = []

        for assignment in assignments:
            metrics = self._case_metrics(assignment)
            if metrics["dice_score"] is not None:
                dice_values.append(metrics["dice_score"])
            if metrics["iou_score"] is not None:
                iou_values.append(metrics["iou_score"])
            if metrics["precision_score"] is not None:
                precision_values.append(metrics["precision_score"])
            if metrics["recall_score"] is not None:
                recall_values.append(metrics["recall_score"])
            if metrics["classification_correct"] is not None:
                class_values.append(metrics["classification_correct"])
            if metrics["grade_correct"] is not None:
                grade_values.append(metrics["grade_correct"])
            if metrics["grade_absolute_error"] is not None:
                grade_errors.append(metrics["grade_absolute_error"])
            if metrics["total_time_seconds"] is not None:
                time_values.append(metrics["total_time_seconds"])
            if metrics["average_time_per_slice_seconds"] is not None:
                time_per_slice_values.append(metrics["average_time_per_slice_seconds"])
            if metrics["ai_dice_score"] is not None:
                ai_dice_values.append(metrics["ai_dice_score"])
            if metrics["reviewed_dice_score"] is not None:
                reviewed_dice_values.append(metrics["reviewed_dice_score"])
            if metrics["dice_improvement"] is not None:
                dice_improvement_values.append(metrics["dice_improvement"])
            if metrics["ai_iou_score"] is not None:
                ai_iou_values.append(metrics["ai_iou_score"])
            if metrics["reviewed_iou_score"] is not None:
                reviewed_iou_values.append(metrics["reviewed_iou_score"])
            if metrics["iou_improvement"] is not None:
                iou_improvement_values.append(metrics["iou_improvement"])
            if metrics["ai_classification_correct"] is not None:
                ai_class_values.append(metrics["ai_classification_correct"])
            if metrics["ai_grade_correct"] is not None:
                ai_grade_values.append(metrics["ai_grade_correct"])

        return ExpertSessionSummaryRead(
            session_id=session_id,
            session_name=str(metadata.get("expert_session_name") or "Annotation Session"),
            expert_id=first.user_id,
            study_arm=first.study_arm.code,
            status=self._session_status(assignments),
            total_cases=total_cases,
            submitted_cases=submitted_cases,
            progress_text=f"{submitted_cases}/{total_cases}",
            avg_dice=self._avg(dice_values),
            avg_iou=self._avg(iou_values),
            avg_precision=self._avg(precision_values),
            avg_recall=self._avg(recall_values),
            classification_accuracy=self._accuracy(class_values),
            grade_accuracy=self._accuracy(grade_values),
            avg_grade_absolute_error=self._avg(grade_errors),
            total_session_time_seconds=sum(time_values) if time_values else None,
            avg_time_per_case_seconds=self._avg(time_values),
            avg_time_per_slice_seconds=self._avg(time_per_slice_values),
            avg_ai_dice=self._avg(ai_dice_values),
            avg_reviewed_dice=self._avg(reviewed_dice_values),
            avg_dice_improvement=self._avg(dice_improvement_values),
            avg_ai_iou=self._avg(ai_iou_values),
            avg_reviewed_iou=self._avg(reviewed_iou_values),
            avg_iou_improvement=self._avg(iou_improvement_values),
            ai_classification_accuracy=self._accuracy(ai_class_values),
            ai_grade_accuracy=self._accuracy(ai_grade_values),
            started_at=first.assigned_at,
        )

    @staticmethod
    def _slice_indices_from_request(payload: ExpertSessionStartRequest) -> list[int]:
        if payload.slice_indices:
            indices = payload.slice_indices
        elif payload.slice_start is not None and payload.slice_end is not None:
            indices = list(range(payload.slice_start, payload.slice_end + 1))
        else:
            indices = settings.ANNOTATION_SLICE_INDICES
        cleaned = sorted({int(value) for value in indices})
        if not cleaned or cleaned[0] < 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid annotation slice indices")
        return cleaned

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

    @staticmethod
    def _natural_case_sort_key(case_code: str) -> tuple[str, int, str]:
        value = case_code or ""
        match = re.match(r"^(.*?)(\d+)$", value)
        if match:
            return (match.group(1).lower(), int(match.group(2)), value.lower())
        return (value.lower(), -1, value.lower())

    def _queue_case_read(self, case: Case, user: User) -> ExpertQueueCaseRead:
        completed = self.db.scalar(
            select(Assignment)
            .where(
                Assignment.case_id == case.id,
                Assignment.user_id == user.id,
                Assignment.status.has(code="APPROVED") | Assignment.status.has(code="SUBMITTED"),
            )
            .limit(1)
        )
        input_modalities = sorted({item.modality_type.code for item in case.files if item.modality_type.code in {"FLAIR", "T1CE"}})
        return ExpertQueueCaseRead(
            case_id=case.id,
            case_code=case.case_code,
            patient_anonymized_id=case.patient_anonymized_id,
            dataset_source=case.dataset_source,
            available_modalities=input_modalities,
            is_ready_for_annotation=True,
            already_completed_by_expert=completed is not None,
        )

    def _is_case_ready(self, case: Case) -> bool:
        modalities = {item.modality_type.code for item in case.files if not item.storage_object.is_deleted}
        active_reference = self.db.scalar(
            select(SegmentationVersion).where(
                SegmentationVersion.case_id == case.id,
                SegmentationVersion.is_active_reference.is_(True),
            )
        )
        return (
            "FLAIR" in modalities
            and "T1CE" in modalities
            and active_reference is not None
            and case.ground_truth_tumor_type_id is not None
            and case.ground_truth_grade_id is not None
        )

    def _active_assignment_for_user_case(self, user_id: UUID, case_id: UUID, study_arm_id: int) -> Assignment | None:
        return self.db.scalar(
            select(Assignment)
            .where(
                Assignment.user_id == user_id,
                Assignment.case_id == case_id,
                Assignment.study_arm_id == study_arm_id,
                Assignment.cancelled_at.is_(None),
            )
            .limit(1)
        )

    def _session_name_exists(self, user_id: UUID, session_name: str) -> bool:
        existing = self.db.scalar(
            select(Assignment.id)
            .where(
                Assignment.user_id == user_id,
                Assignment.metadata_json["expert_session_name"].astext == session_name,
                Assignment.metadata_json["expert_session_id"].astext.is_not(None),
            )
            .limit(1)
        )
        return existing is not None

    def _assignments_for_session(self, session_id: UUID, user: User) -> list[Assignment]:
        return list(
            self.db.scalars(
                select(Assignment)
                .options(
                    selectinload(Assignment.case),
                    selectinload(Assignment.status),
                    selectinload(Assignment.study_arm),
                )
                .where(
                    Assignment.user_id == user.id,
                    Assignment.metadata_json["expert_session_id"].astext == str(session_id),
                    Assignment.cancelled_at.is_(None),
                )
                .order_by(Assignment.metadata_json["session_order_index"].astext)
            )
        )

    @staticmethod
    def _session_status(assignments: list[Assignment]) -> str:
        if all(assignment.status.code in {"SUBMITTED", "APPROVED"} for assignment in assignments):
            return "COMPLETED"
        if any(assignment.status.code in {"SUBMITTED", "APPROVED"} for assignment in assignments):
            return "PARTIALLY_SUBMITTED"
        if any(assignment.status.code == "IN_PROGRESS" for assignment in assignments):
            return "IN_PROGRESS"
        if all(assignment.status.code == "CANCELLED" for assignment in assignments):
            return "CANCELLED"
        return "NOT_STARTED"

    @staticmethod
    def _avg(values: list[float | int]) -> float | None:
        return float(sum(values) / len(values)) if values else None

    @staticmethod
    def _accuracy(values: list[bool]) -> float | None:
        return float(sum(1 for value in values if value) / len(values)) if values else None

    def _case_metrics(self, assignment: Assignment) -> dict:
        reviewed_segmentation = self.db.scalar(
            select(SegmentationMetric)
            .where(
                SegmentationMetric.assignment_id == assignment.id,
                SegmentationMetric.metadata_json["metric_source"].astext != "AI_ONLY",
            )
            .order_by(SegmentationMetric.calculated_at.desc())
            .limit(1)
        )
        reviewed_diagnostic = self.db.scalar(
            select(DiagnosticMetric)
            .where(
                DiagnosticMetric.assignment_id == assignment.id,
                DiagnosticMetric.metadata_json["metric_source"].astext != "AI_ONLY",
            )
            .order_by(DiagnosticMetric.calculated_at.desc())
            .limit(1)
        )
        ai_segmentation = self.db.scalar(
            select(SegmentationMetric)
            .where(
                SegmentationMetric.assignment_id == assignment.id,
                SegmentationMetric.metadata_json["metric_source"].astext == "AI_ONLY",
            )
            .order_by(SegmentationMetric.calculated_at.desc())
            .limit(1)
        )
        ai_diagnostic = self.db.scalar(
            select(DiagnosticMetric)
            .where(
                DiagnosticMetric.assignment_id == assignment.id,
                DiagnosticMetric.metadata_json["metric_source"].astext == "AI_ONLY",
            )
            .order_by(DiagnosticMetric.calculated_at.desc())
            .limit(1)
        )
        time_metric = self.db.scalar(
            select(TimeEfficiencyMetric)
            .where(TimeEfficiencyMetric.assignment_id == assignment.id)
            .order_by(TimeEfficiencyMetric.calculated_at.desc())
            .limit(1)
        )
        time_metadata = time_metric.metadata_json if time_metric else {}
        total_time = float(time_metric.total_elapsed_seconds) if time_metric and time_metric.total_elapsed_seconds is not None else None
        avg_time_per_slice = time_metadata.get("average_time_per_slice_seconds") if isinstance(time_metadata, dict) else None
        ai_dice = float(ai_segmentation.dice_score) if ai_segmentation and ai_segmentation.dice_score is not None else None
        reviewed_dice = float(reviewed_segmentation.dice_score) if reviewed_segmentation and reviewed_segmentation.dice_score is not None else None
        ai_iou = float(ai_segmentation.iou_score) if ai_segmentation and ai_segmentation.iou_score is not None else None
        reviewed_iou = float(reviewed_segmentation.iou_score) if reviewed_segmentation and reviewed_segmentation.iou_score is not None else None
        return {
            "dice_score": reviewed_dice,
            "iou_score": reviewed_iou,
            "precision_score": float(reviewed_segmentation.precision_score) if reviewed_segmentation and reviewed_segmentation.precision_score is not None else None,
            "recall_score": float(reviewed_segmentation.recall_score) if reviewed_segmentation and reviewed_segmentation.recall_score is not None else None,
            "classification_correct": reviewed_diagnostic.classification_correct if reviewed_diagnostic else None,
            "grade_correct": reviewed_diagnostic.grading_correct if reviewed_diagnostic else None,
            "grade_absolute_error": reviewed_diagnostic.grade_absolute_error if reviewed_diagnostic else None,
            "total_time_seconds": total_time,
            "average_time_per_slice_seconds": float(avg_time_per_slice) if avg_time_per_slice is not None else None,
            "ai_dice_score": ai_dice,
            "reviewed_dice_score": reviewed_dice,
            "dice_improvement": reviewed_dice - ai_dice if reviewed_dice is not None and ai_dice is not None else None,
            "ai_iou_score": ai_iou,
            "reviewed_iou_score": reviewed_iou,
            "iou_improvement": reviewed_iou - ai_iou if reviewed_iou is not None and ai_iou is not None else None,
            "ai_classification_correct": ai_diagnostic.classification_correct if ai_diagnostic else None,
            "ai_grade_correct": ai_diagnostic.grading_correct if ai_diagnostic else None,
        }

    def _session_case_read(self, assignment: Assignment, index: int) -> ExpertSessionCaseRead:
        metrics = self._case_metrics(assignment)
        return ExpertSessionCaseRead(
            case_id=assignment.case_id,
            case_code=assignment.case.case_code,
            assignment_id=assignment.id,
            status=assignment.status.code,
            order_index=int((assignment.metadata_json or {}).get("session_order_index") or index),
            read_only=assignment.status.code in {"SUBMITTED", "APPROVED"},
            **metrics,
        )

    def _session_read(
        self,
        session_id: UUID,
        session_name: str,
        study_arm: str,
        slice_start: int,
        slice_end: int,
        slice_indices: list[int],
        started_at: datetime,
        assignments: list[Assignment],
    ) -> ExpertSessionRead:
        return ExpertSessionRead(
            session_id=session_id,
            session_name=session_name,
            study_arm=study_arm,
            slice_start=slice_start,
            slice_end=slice_end,
            slice_indices=slice_indices,
            started_at=started_at,
            cases=[self._session_case_read(assignment, index) for index, assignment in enumerate(assignments, start=1)],
        )
