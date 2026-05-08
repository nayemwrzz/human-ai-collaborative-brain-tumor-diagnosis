import base64
import os
import tempfile
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import httpx
import nibabel as nib
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.ai import AiDiagnosticOutput, AiRun, AiSegmentationOutput
from app.models.assignment import Assignment
from app.models.case import Case, CaseFile
from app.models.lookup import TumorType, WhoGrade
from app.models.metrics import DiagnosticMetric, SegmentationMetric
from app.models.segmentation import SegmentationVersion
from app.models.user import User
from app.repositories.lookup_repository import LookupRepository
from app.repositories.storage_repository import StorageRepository
from app.schemas.ai import AiPredictionRead, AiResultRead, AiSegmentationRead, AiStatusRead
from app.schemas.metrics import MetricResultRead
from app.services.metrics_service import MetricsService
from app.services.minio_service import MinioService
from app.services.storage_service import StorageService


class AiClientService:
    """HTTP client for the existing external model server."""

    def __init__(self) -> None:
        self.base_url = settings.AI_API_BASE_URL.rstrip("/")
        self.timeout = settings.AI_API_TIMEOUT_SECONDS

    def check_status(self) -> AiStatusRead:
        try:
            with httpx.Client(timeout=10) as client:
                health = client.get(f"{self.base_url}/health")
                health.raise_for_status()
                models = client.get(f"{self.base_url}/models/status")
                models.raise_for_status()
            return AiStatusRead(api_available=True, health=health.json(), models=models.json())
        except Exception as exc:
            return AiStatusRead(api_available=False, health=None, models=None, error=str(exc))

    def run_full_diagnosis(
        self,
        *,
        files: dict[str, tuple[str, bytes]],
        patient_id: str,
        slice_numbers: list[int],
    ) -> dict:
        print(
            "[AI multipart] preparing /predict/full "
            f"patient_id={patient_id} slice_numbers={','.join(str(value) for value in slice_numbers)}",
            flush=True,
        )
        for modality_code, form_field in {
            "FLAIR": "flair_file",
            "T1CE": "t1ce_file",
            "T1": "t1_file",
            "T2": "t2_file",
            "SEG_GT": "seg_file",
        }.items():
            if modality_code not in files:
                continue
            filename, file_bytes = files[modality_code]
            source = "GROUND_TRUTH_FETS" if modality_code == "SEG_GT" else modality_code
            print(
                "[AI multipart] "
                f"{form_field} <- source={source} filename={filename} size_bytes={len(file_bytes)}",
                flush=True,
            )
        multipart = {
            "flair_file": (files["FLAIR"][0], files["FLAIR"][1], "application/gzip"),
            "t1ce_file": (files["T1CE"][0], files["T1CE"][1], "application/gzip"),
            "t1_file": (files["T1"][0], files["T1"][1], "application/gzip"),
            "t2_file": (files["T2"][0], files["T2"][1], "application/gzip"),
        }
        if "SEG_GT" in files:
            multipart["seg_file"] = (files["SEG_GT"][0], files["SEG_GT"][1], "application/gzip")
        data = {
            "patient_id": patient_id,
            "tta_rounds": "1",
            "slice_numbers": ",".join(str(value) for value in slice_numbers),
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(f"{self.base_url}/predict/full", files=multipart, data=data)
        except httpx.TimeoutException as exc:
            raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="AI diagnosis timed out") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI server unavailable: {exc}") from exc
        if response.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI server error: {response.text}")
        payload = response.json()
        if not payload.get("segmentation", {}).get("nifti_segmentation_base64"):
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI response did not include a NIfTI segmentation")
        payload.update(
            {
                "endpoints_used": ["/predict/full"],
                "seg_file_sent_to_full": "SEG_GT" in files,
                "seg_file_sent_to_classification": "SEG_GT" in files,
                "seg_file_sent_to_grading": "SEG_GT" in files,
                "seg_file_source": "GROUND_TRUTH_FETS",
                "api_orchestration": "full_with_ground_truth_seg_file",
            }
        )
        return payload


class AiWorkflowService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.lookup_repository = LookupRepository(db)
        self.storage_repository = StorageRepository(db)
        self.storage_service = StorageService(db)
        self.minio = MinioService()
        self.client = AiClientService()

    def status(self, user: User) -> AiStatusRead:
        if user.role.code not in {"ADMIN", "RESEARCHER", "AI_POWERED_EXPERT"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AI status access denied")
        return self.client.check_status()

    def run_ai_for_session_case(
        self,
        *,
        session_id: UUID,
        case_id: UUID,
        user: User,
        slice_indices: list[int],
        force_rerun: bool = False,
    ) -> AiResultRead:
        if user.role.code != "AI_POWERED_EXPERT":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AI diagnosis requires an AI-powered expert account")
        assignment = self._get_session_assignment(session_id, case_id, user)
        self._ensure_editable(assignment)
        if assignment.ai_run_id and not force_rerun:
            existing = self.get_ai_result_for_session_case(session_id=session_id, case_id=case_id, user=user)
            if existing and existing.status == "COMPLETED":
                return existing

        case_files = self._required_ai_files(assignment)
        missing = [code for code in ["FLAIR", "T1CE", "T1", "T2", "SEG_GT"] if code not in case_files]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "AI diagnosis requires exact MinIO files: brain_flair.nii.gz, brain_t1.nii.gz, "
                    "brain_t1ce.nii.gz, brain_t2.nii.gz, and tumorseg_FeTS.nii.gz."
                ),
            )

        ai_run = AiRun(
            case_id=assignment.case_id,
            requested_by=user.id,
            status="RUNNING",
            started_at=datetime.now(timezone.utc),
            request_payload_json={
                "session_id": str(session_id),
                "slice_start": min(slice_indices),
                "slice_end": max(slice_indices),
                "slice_numbers": slice_indices,
                "ai_api_base_url": settings.AI_API_BASE_URL,
                "endpoints_planned": ["/predict/full"],
                "seg_file_source": "GROUND_TRUTH_FETS",
                "seg_file_sent_to_full": True,
            },
        )
        self.db.add(ai_run)
        self.db.commit()
        self.db.refresh(ai_run)

        t0 = time.time()
        try:
            file_payload = self._download_ai_files(case_files)
            raw_response = self.client.run_full_diagnosis(
                files=file_payload,
                patient_id=assignment.case.case_code,
                slice_numbers=slice_indices,
            )
            nifti_bytes = self._binary_source_space_nifti(
                raw_response["segmentation"]["nifti_segmentation_base64"],
                source_bytes=file_payload["FLAIR"][1],
                source_object_key=case_files["FLAIR"].storage_object.object_key,
            )
            storage_object = self.storage_service.upload_file(
                file_data=nifti_bytes,
                object_key=self._ai_segmentation_key(assignment, session_id, case_id, ai_run.id, force_rerun),
                content_type="application/gzip",
                original_filename="ai_initial_segmentation.nii.gz",
                created_by_user_id=user.id,
                metadata_json={
                    "ai_run_id": str(ai_run.id),
                    "session_id": str(session_id),
                    "slice_indices": slice_indices,
                    "region_stats": raw_response.get("segmentation", {}).get("region_stats", {}),
                    "segmentation_used_for_classification": True,
                    "segmentation_source_for_classification": "GROUND_TRUTH_FETS",
                    "seg_file_source": "tumorseg_FeTS.nii.gz",
                    "api_orchestration": "full_with_ground_truth_seg_file",
                },
            )
            source_type = self.lookup_repository.segmentation_source_by_code("AI_INITIAL")
            if source_type is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="AI_INITIAL source type missing")
            segmentation = SegmentationVersion(
                assignment_id=assignment.id,
                case_id=assignment.case_id,
                user_id=user.id,
                ai_run_id=ai_run.id,
                source_type_id=source_type.id,
                storage_object_id=storage_object.id,
                version_number=self._next_segmentation_version(assignment.id),
                label_schema_json={"0": "background", "1": "tumor"},
                is_final=False,
                save_reason="ai_initial",
                metadata_json={
                    "session_id": str(session_id),
                    "slice_start": min(slice_indices),
                    "slice_end": max(slice_indices),
                    "slice_indices": slice_indices,
                    "region_stats": raw_response.get("segmentation", {}).get("region_stats", {}),
                    "segmentation_used_for_classification": True,
                    "segmentation_source_for_classification": "GROUND_TRUTH_FETS",
                    "seg_file_sent_to_classification": True,
                    "seg_file_sent_to_grading": True,
                    "seg_file_source": "tumorseg_FeTS.nii.gz",
                    "api_orchestration": "full_with_ground_truth_seg_file",
                },
            )
            self.db.add(segmentation)
            self.db.flush()

            self.db.add(
                AiSegmentationOutput(
                    ai_run_id=ai_run.id,
                    case_id=assignment.case_id,
                    storage_object_id=storage_object.id,
                    label_schema_json={"0": "background", "1": "tumor"},
                    metadata_json={
                        "segmentation_version_id": str(segmentation.id),
                        "region_stats": raw_response.get("segmentation", {}).get("region_stats", {}),
                        "segmentation_used_for_classification": True,
                        "segmentation_source_for_classification": "GROUND_TRUTH_FETS",
                        "seg_file_source": "tumorseg_FeTS.nii.gz",
                        "api_orchestration": "full_with_ground_truth_seg_file",
                    },
                )
            )
            diagnostic = self._create_ai_diagnostic(ai_run, assignment, raw_response)
            self.db.add(diagnostic)

            ai_run.status = "COMPLETED"
            ai_run.completed_at = datetime.now(timezone.utc)
            ai_run.total_processing_time_seconds = self._decimal(raw_response.get("processing_time_seconds") or (time.time() - t0))
            ai_run.response_payload_json = raw_response
            assignment.ai_run_id = ai_run.id
            assignment.metadata_json = {
                **(assignment.metadata_json or {}),
                "ai_run_id": str(ai_run.id),
                "ai_status": "COMPLETED",
            }
            self.db.flush()
            metrics = MetricsService(self.db).calculate_ai_only_metrics(
                assignment=assignment,
                ai_run=ai_run,
                ai_segmentation=segmentation,
                ai_diagnostic=diagnostic,
                slice_indices=slice_indices,
                commit=False,
            )
            self.db.commit()
            return self._result_read(assignment, ai_run, segmentation, diagnostic, metrics, slice_indices)
        except Exception as exc:
            self.db.rollback()
            persisted = self.db.get(AiRun, ai_run.id)
            if persisted is not None:
                persisted.status = "FAILED"
                persisted.completed_at = datetime.now(timezone.utc)
                persisted.total_processing_time_seconds = self._decimal(time.time() - t0)
                persisted.error_message = str(getattr(exc, "detail", exc))
                self.db.commit()
            if isinstance(exc, HTTPException):
                raise
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"AI diagnosis failed: {exc}") from exc

    def get_ai_result_for_session_case(self, *, session_id: UUID, case_id: UUID, user: User) -> AiResultRead | None:
        assignment = self._get_session_assignment(session_id, case_id, user)
        if assignment.ai_run_id is None:
            return None
        ai_run = self.db.get(AiRun, assignment.ai_run_id)
        if ai_run is None:
            return None
        segmentation = self.db.scalar(
            select(SegmentationVersion)
            .options(selectinload(SegmentationVersion.storage_object))
            .where(SegmentationVersion.assignment_id == assignment.id, SegmentationVersion.ai_run_id == ai_run.id)
            .order_by(SegmentationVersion.created_at.desc())
            .limit(1)
        )
        diagnostic = self.db.scalar(select(AiDiagnosticOutput).where(AiDiagnosticOutput.ai_run_id == ai_run.id).limit(1))
        metrics = self._metric_result_for_ai_run(assignment, ai_run)
        return self._result_read(assignment, ai_run, segmentation, diagnostic, metrics, self._slice_indices(assignment))

    def get_ai_result_for_assignment(self, assignment: Assignment, user: User) -> AiResultRead | None:
        metadata = assignment.metadata_json or {}
        session_id = metadata.get("expert_session_id")
        if not session_id or assignment.ai_run_id is None:
            return None
        if user.role.code not in {"ADMIN", "RESEARCHER"} and user.id != assignment.user_id:
            return None
        return self.get_ai_result_for_session_case(session_id=UUID(str(session_id)), case_id=assignment.case_id, user=user)

    def _get_session_assignment(self, session_id: UUID, case_id: UUID, user: User) -> Assignment:
        assignment = self.db.scalar(
            select(Assignment)
            .options(
                selectinload(Assignment.case).selectinload(Case.files).selectinload(CaseFile.modality_type),
                selectinload(Assignment.case).selectinload(Case.files).selectinload(CaseFile.storage_object),
                selectinload(Assignment.status),
                selectinload(Assignment.study_arm),
            )
            .where(
                Assignment.user_id == user.id,
                Assignment.case_id == case_id,
                Assignment.metadata_json["expert_session_id"].astext == str(session_id),
                Assignment.cancelled_at.is_(None),
            )
            .limit(1)
        )
        if assignment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case is not part of this expert session")
        return assignment

    @staticmethod
    def _ensure_editable(assignment: Assignment) -> None:
        if assignment.status.code in {"SUBMITTED", "APPROVED", "COMPLETED"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This case has already been submitted and can no longer be edited.")

    @staticmethod
    def _slice_indices(assignment: Assignment) -> list[int]:
        raw = (assignment.metadata_json or {}).get("annotation_slice_indices")
        if isinstance(raw, list) and raw:
            return sorted({int(value) for value in raw})
        return list(settings.ANNOTATION_SLICE_INDICES)

    @staticmethod
    def _required_ai_files(assignment: Assignment) -> dict[str, CaseFile]:
        exact_filenames = {
            "FLAIR": "brain_flair.nii.gz",
            "T1": "brain_t1.nii.gz",
            "T1CE": "brain_t1ce.nii.gz",
            "T2": "brain_t2.nii.gz",
            "SEG_GT": "tumorseg_fets.nii.gz",
        }
        selected: dict[str, CaseFile] = {}
        for case_file in assignment.case.files:
            if case_file.storage_object.is_deleted:
                continue
            code = case_file.modality_type.code
            expected_filename = exact_filenames.get(code)
            if expected_filename and AiWorkflowService._storage_basename(case_file).lower() == expected_filename:
                selected[code] = case_file
        return selected

    @staticmethod
    def _storage_basename(case_file: CaseFile) -> str:
        storage_object = case_file.storage_object
        filename = storage_object.original_filename or storage_object.object_key.rsplit("/", 1)[-1]
        return filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]

    def _download_ai_files(self, case_files: dict[str, CaseFile]) -> dict[str, tuple[str, bytes]]:
        downloaded: dict[str, tuple[str, bytes]] = {}
        for code, case_file in case_files.items():
            storage_object = case_file.storage_object
            filename = storage_object.original_filename or storage_object.object_key.rsplit("/", 1)[-1]
            print(
                "[AI MinIO] downloading "
                f"modality={code} object_key={storage_object.object_key} "
                f"filename={filename} is_registered={case_file.is_registered} is_primary={case_file.is_primary}",
                flush=True,
            )
            file_bytes = self.minio.download_file(storage_object.object_key)
            print(
                "[AI MinIO] downloaded "
                f"modality={code} object_key={storage_object.object_key} size_bytes={len(file_bytes)}",
                flush=True,
            )
            downloaded[code] = (filename, file_bytes)
        return downloaded

    def _create_ai_diagnostic(self, ai_run: AiRun, assignment: Assignment, raw_response: dict) -> AiDiagnosticOutput:
        classification = raw_response.get("classification", {})
        grading = raw_response.get("grading", {})
        tumor_type = self._tumor_type_from_label(classification.get("predicted_class"))
        grade = self._grade_from_label(grading.get("predicted_class"))
        return AiDiagnosticOutput(
            ai_run_id=ai_run.id,
            case_id=assignment.case_id,
            predicted_tumor_type_id=tumor_type.id if tumor_type else None,
            tumor_type_confidence=self._decimal(classification.get("confidence")),
            tumor_type_probabilities_json=classification.get("class_probabilities") or {},
            predicted_grade_id=grade.id if grade else None,
            grade_confidence=self._decimal(grading.get("confidence")),
            grade_probabilities_json=grading.get("class_probabilities") or {},
            raw_output_json={"classification": classification, "grading": grading},
        )

    def _ai_segmentation_key(self, assignment: Assignment, session_id: UUID, case_id: UUID, ai_run_id: UUID, force_rerun: bool) -> str:
        prefix = f"{assignment.case.dataset_source or 'UNKNOWN_DATASET'}/{assignment.case.case_code}/ai/{session_id}/{case_id}"
        base_key = f"{prefix}/ai_initial_segmentation.nii.gz"
        if force_rerun or self.storage_repository.get_active_by_object_key(base_key) is not None:
            return f"{prefix}/ai_initial_segmentation_{ai_run_id}.nii.gz"
        return base_key

    def _next_segmentation_version(self, assignment_id: UUID) -> int:
        current = self.db.scalar(
            select(SegmentationVersion.version_number)
            .where(SegmentationVersion.assignment_id == assignment_id)
            .order_by(SegmentationVersion.version_number.desc())
            .limit(1)
        )
        return int(current or 0) + 1

    def _binary_source_space_nifti(self, b64_value: str, *, source_bytes: bytes, source_object_key: str) -> bytes:
        try:
            ai_bytes = base64.b64decode(b64_value)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI segmentation base64 could not be decoded") from exc
        ai_img = self._load_nifti(ai_bytes, ".nii.gz")
        source_suffix = ".nii.gz" if source_object_key.lower().endswith(".nii.gz") else (Path(source_object_key).suffix or ".nii")
        source_img = self._load_nifti(source_bytes, source_suffix)
        if ai_img.shape[:3] != source_img.shape[:3]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"AI segmentation shape {ai_img.shape[:3]} does not match source MRI shape {source_img.shape[:3]}",
            )
        binary = np.where(ai_img.get_fdata() > 0, 1, 0).astype(np.uint8)
        header = source_img.header.copy()
        header.set_data_dtype(np.uint8)
        header["scl_slope"] = 1
        header["scl_inter"] = 0
        return self._dump_nifti(nib.Nifti1Image(binary, source_img.affine, header=header))

    @staticmethod
    def _load_nifti(data: bytes, suffix: str) -> nib.Nifti1Image:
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

    @staticmethod
    def _dump_nifti(image: nib.Nifti1Image) -> bytes:
        fd, path = tempfile.mkstemp(suffix=".nii.gz")
        os.close(fd)
        try:
            nib.save(image, path)
            with open(path, "rb") as output:
                return output.read()
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _tumor_type_from_label(self, label: str | None) -> TumorType | None:
        if not label:
            return None
        code = self._normalize_label(label)
        tumor = self.db.scalar(select(TumorType).where(TumorType.code == code))
        if tumor is not None:
            return tumor
        return self.db.scalar(select(TumorType).where(TumorType.code == "GLIOMA"))

    def _grade_from_label(self, label: str | None) -> WhoGrade | None:
        if not label:
            return None
        normalized = self._normalize_label(label)
        aliases = {
            "GRADE_II": "GRADE_2",
            "GRADE_III": "GRADE_3",
            "GRADE_IV": "GRADE_4",
            "GRADEII": "GRADE_2",
            "GRADEIII": "GRADE_3",
            "GRADEIV": "GRADE_4",
            "GRADE2": "GRADE_2",
            "GRADE3": "GRADE_3",
            "GRADE4": "GRADE_4",
        }
        return self.db.scalar(select(WhoGrade).where(WhoGrade.code == aliases.get(normalized, normalized)))

    @staticmethod
    def _normalize_label(label: str) -> str:
        return label.strip().upper().replace("-", "_").replace(" ", "_")

    @staticmethod
    def _decimal(value) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except Exception:
            return None

    def _metric_result_for_ai_run(self, assignment: Assignment, ai_run: AiRun) -> MetricResultRead | None:
        segmentation = self.db.scalar(
            select(SegmentationMetric)
            .where(
                SegmentationMetric.assignment_id == assignment.id,
                SegmentationMetric.metadata_json["ai_run_id"].astext == str(ai_run.id),
                SegmentationMetric.metadata_json["metric_source"].astext == "AI_ONLY",
            )
            .order_by(SegmentationMetric.calculated_at.desc())
            .limit(1)
        )
        diagnostic = self.db.scalar(
            select(DiagnosticMetric)
            .where(DiagnosticMetric.assignment_id == assignment.id, DiagnosticMetric.ai_run_id == ai_run.id)
            .order_by(DiagnosticMetric.calculated_at.desc())
            .limit(1)
        )
        if segmentation is None and diagnostic is None:
            return None
        metadata = segmentation.metadata_json if segmentation else {}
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
            total_time_seconds=float(ai_run.total_processing_time_seconds) if ai_run.total_processing_time_seconds is not None else None,
            average_time_per_slice_seconds=None,
            per_slice_dice=metadata.get("per_slice_dice", []) if isinstance(metadata, dict) else [],
            segmentation_metric_id=segmentation.id if segmentation else None,
            diagnostic_metric_id=diagnostic.id if diagnostic else None,
        )

    def _result_read(
        self,
        assignment: Assignment,
        ai_run: AiRun,
        segmentation: SegmentationVersion | None,
        diagnostic: AiDiagnosticOutput | None,
        metrics: MetricResultRead | None,
        slice_indices: list[int],
    ) -> AiResultRead:
        raw = ai_run.response_payload_json or {}
        classification = raw.get("classification", {}) if isinstance(raw, dict) else {}
        grading = raw.get("grading", {}) if isinstance(raw, dict) else {}
        return AiResultRead(
            ai_run_id=ai_run.id,
            status=ai_run.status,
            classification=AiPredictionRead(
                predicted_label=classification.get("predicted_class"),
                confidence=float(classification["confidence"]) if classification.get("confidence") is not None else None,
                probabilities=classification.get("class_probabilities") or {},
                tumor_type_id=diagnostic.predicted_tumor_type_id if diagnostic else None,
            ) if diagnostic or classification else None,
            grading=AiPredictionRead(
                predicted_label=grading.get("predicted_class"),
                confidence=float(grading["confidence"]) if grading.get("confidence") is not None else None,
                probabilities=grading.get("class_probabilities") or {},
                who_grade_id=diagnostic.predicted_grade_id if diagnostic else None,
            ) if diagnostic or grading else None,
            segmentation=AiSegmentationRead(
                storage_object_id=segmentation.storage_object_id,
                segmentation_version_id=segmentation.id,
                download_url=self.storage_service.get_presigned_download_url(segmentation.storage_object.object_key),
                slice_start=min(slice_indices),
                slice_end=max(slice_indices),
                slice_indices=slice_indices,
            ) if segmentation else None,
            ai_metrics=metrics,
            error_message=ai_run.error_message,
            processing_time_seconds=float(ai_run.total_processing_time_seconds) if ai_run.total_processing_time_seconds is not None else None,
        )
