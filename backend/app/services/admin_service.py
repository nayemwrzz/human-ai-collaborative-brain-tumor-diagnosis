from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.audit import AuditLog
from app.models.assignment import Assignment
from app.models.case import Case, CaseFile
from app.models.lookup import AssignmentStatus, StudyArm
from app.models.metrics import DiagnosticMetric, SegmentationMetric, TimeEfficiencyMetric
from app.models.segmentation import SegmentationVersion
from app.models.storage import StorageObject
from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.case_repository import CaseRepository
from app.repositories.lookup_repository import LookupRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.repositories.storage_repository import StorageRepository
from app.schemas.admin import (
    ActiveGroundTruthRead,
    AdminAssignmentCreateRequest,
    AdminAssignmentRead,
    AdminCaseDetailRead,
    AdminCaseFileRead,
    AdminCaseListItemRead,
    AdminCaseUpdateRequest,
    AdminDashboardSummaryRead,
    AdminExpertSessionCaseRead,
    AdminExpertSessionRead,
    CaseReadinessRead,
    ExpertUserRead,
    PaginatedAdminCasesRead,
    PaginatedAdminExpertSessionsRead,
    PatientUploadResponse,
)
from app.services.nifti_detection import (
    choose_default_ground_truth,
    detect_nifti_file_type,
    sanitize_filename,
    sanitize_path_part,
)
from app.services.storage_service import StorageService


class AdminService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.case_repository = CaseRepository(db)
        self.assignment_repository = AssignmentRepository(db)
        self.lookup_repository = LookupRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.storage_repository = StorageRepository(db)
        self.storage_service = StorageService(db)

    def dashboard_summary(self) -> AdminDashboardSummaryRead:
        cases, _ = self.case_repository.list_cases(page=1, page_size=5)
        assignments = self._list_assignments_raw(page=1, page_size=5)[0]
        all_cases, _ = self.case_repository.list_cases(page=1, page_size=100)
        total_cases = self.db.scalar(select(func.count(Case.id)).where(Case.deleted_at.is_(None))) or 0
        total_assignments = self.db.scalar(select(func.count(Assignment.id))) or 0
        return AdminDashboardSummaryRead(
            total_cases=int(total_cases),
            cases_ready_for_assignment=sum(1 for case in all_cases if self.get_case_readiness(case).is_ready_for_assignment),
            cases_missing_required_files=sum(1 for case in all_cases if not self.get_case_readiness(case).is_ready_for_assignment),
            total_assignments=int(total_assignments),
            assignments_pending=self._assignment_count("ASSIGNED"),
            assignments_in_progress=self._assignment_count("IN_PROGRESS"),
            assignments_submitted=self._assignment_count("SUBMITTED"),
            assignments_completed=self._assignment_count("APPROVED"),
            total_experts=self._user_count("EXPERT"),
            total_ai_powered_experts=self._user_count("AI_POWERED_EXPERT"),
            recent_cases=[self._case_list_item(case) for case in cases],
            recent_assignments=[self._assignment_read(assignment) for assignment in assignments],
        )

    def list_cases(
        self,
        *,
        search: str | None,
        dataset_source: str | None,
        status_code: str | None,
        ready_for_assignment: bool | None,
        page: int,
        page_size: int,
    ) -> PaginatedAdminCasesRead:
        cases, total = self.case_repository.list_cases(
            search=search,
            dataset_source=dataset_source,
            status_code=status_code,
            page=page,
            page_size=page_size,
        )
        items = [self._case_list_item(case) for case in cases]
        if ready_for_assignment is not None:
            items = [item for item in items if item.readiness.is_ready_for_assignment == ready_for_assignment]
            total = len(items)
        return PaginatedAdminCasesRead(items=items, total=total, page=page, page_size=page_size)

    def get_case_detail(self, case_id: UUID) -> AdminCaseDetailRead:
        case = self.case_repository.get(case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        return self._case_detail(case)

    async def upload_patient(
        self,
        *,
        dataset_name: str,
        patient_id: str,
        tumor_type_id: int,
        who_grade_id: int,
        notes: str | None,
        active_ground_truth_filename: str | None,
        duplicate_strategy: str,
        files: list[UploadFile],
        user: User,
    ) -> PatientUploadResponse:
        dataset = self._safe_part(dataset_name, "dataset_name")
        patient = self._safe_part(patient_id, "patient_id")
        self._validate_lookup_ids(tumor_type_id, who_grade_id)
        if not files:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one file is required")
        if duplicate_strategy not in {"ERROR", "ADD_MISSING_ONLY"}:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="REPLACE_EXISTING is TODO; use ERROR or ADD_MISSING_ONLY",
            )

        try:
            safe_filenames = [sanitize_filename(file.filename) for file in files]
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        selected_gt = active_ground_truth_filename or choose_default_ground_truth(safe_filenames)
        if selected_gt is not None:
            selected_gt = sanitize_filename(selected_gt)
            if selected_gt not in safe_filenames and duplicate_strategy == "ERROR":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Active ground truth file was not selected")

        existing_case = self.case_repository.get_by_code(patient)
        if existing_case is not None and duplicate_strategy == "ERROR":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Case {patient} already exists")

        uploaded_keys: list[str] = []
        uploaded_files: list[AdminCaseFileRead] = []
        skipped_files: list[str] = []
        warnings: list[str] = []
        try:
            case = existing_case or self._create_case(patient, dataset, tumor_type_id, who_grade_id, notes, user)
            if existing_case is not None:
                self._update_case_metadata(case, tumor_type_id, who_grade_id, notes, "READY")
                self._audit("CASE_UPDATED", "Case", case.id, user, case_id=case.id)
            else:
                self._audit("CASE_CREATED", "Case", case.id, user, case_id=case.id)

            for upload, safe_name in zip(files, safe_filenames):
                object_key = f"{dataset}/{patient}/{safe_name}"
                existing_object = self.storage_repository.get_active_by_object_key(object_key)
                if existing_object is not None and duplicate_strategy == "ADD_MISSING_ONLY":
                    skipped_files.append(safe_name)
                    if safe_name == selected_gt:
                        self._register_active_ground_truth(case, existing_object, user)
                    continue

                detection = detect_nifti_file_type(safe_name)
                storage_object = await self.storage_service.upload_uploadfile(
                    upload,
                    object_key,
                    user.id,
                    metadata_json={
                        "dataset_name": dataset,
                        "patient_id": patient,
                        "detected_modality": detection.modality,
                        "file_role": detection.file_role,
                    },
                )
                uploaded_keys.append(storage_object.object_key)
                case_file = self._create_case_file(case, storage_object, detection)
                self._audit(
                    "CASE_FILE_UPLOADED",
                    "CaseFile",
                    case_file.id,
                    user,
                    case_id=case.id,
                    metadata={"object_key": storage_object.object_key},
                )
                if safe_name == selected_gt:
                    self._register_active_ground_truth(case, storage_object, user)
                uploaded_files.append(self._case_file_read(case_file, self.segmentation_repository.active_reference_for_case(case.id)))

            readiness = self.get_case_readiness(case)
            warnings.extend(readiness.missing_items)
            self.db.commit()
            refreshed = self.case_repository.get(case.id)
            if refreshed is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Uploaded case could not be loaded")
            active_gt = self._active_ground_truth_read(refreshed.id)
            return PatientUploadResponse(
                case=self._case_detail(refreshed),
                uploaded_files=uploaded_files,
                skipped_files=skipped_files,
                active_ground_truth=active_gt,
                warnings=warnings,
            )
        except Exception:
            self.db.rollback()
            for object_key in uploaded_keys:
                try:
                    self.storage_service.delete_object(object_key)
                except Exception:
                    pass
            raise

    async def upload_case_files(
        self,
        *,
        case_id: UUID,
        active_ground_truth_filename: str | None,
        duplicate_strategy: str,
        files: list[UploadFile],
        user: User,
    ) -> PatientUploadResponse:
        case = self.case_repository.get(case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        return await self.upload_patient(
            dataset_name=case.dataset_source or "UNKNOWN_DATASET",
            patient_id=case.case_code,
            tumor_type_id=case.ground_truth_tumor_type_id or 0,
            who_grade_id=case.ground_truth_grade_id or 0,
            notes=case.notes,
            active_ground_truth_filename=active_ground_truth_filename,
            duplicate_strategy=duplicate_strategy,
            files=files,
            user=user,
        )

    def update_case(self, case_id: UUID, payload: AdminCaseUpdateRequest, user: User) -> AdminCaseDetailRead:
        case = self.case_repository.get(case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        self._update_case_metadata(case, payload.tumor_type_id, payload.who_grade_id, payload.notes, payload.status)
        self._audit("CASE_UPDATED", "Case", case.id, user, case_id=case.id)
        self.db.commit()
        refreshed = self.case_repository.get(case.id)
        if refreshed is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        return self._case_detail(refreshed)

    def delete_case(self, case_id: UUID, user: User) -> dict[str, str]:
        case = self.case_repository.get(case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

        now = datetime.now(timezone.utc)
        cancelled_status = self.lookup_repository.assignment_status_by_code("CANCELLED")
        case.deleted_at = now
        retired_objects: dict[UUID, StorageObject] = {}

        for case_file in case.files:
            retired_objects[case_file.storage_object.id] = case_file.storage_object

        segmentations = self.db.scalars(select(SegmentationVersion).where(SegmentationVersion.case_id == case.id))
        for segmentation in segmentations:
            segmentation.is_active_reference = False
            if segmentation.storage_object is not None:
                retired_objects[segmentation.storage_object.id] = segmentation.storage_object

        deleted_from_minio = 0
        for storage_object in retired_objects.values():
            original_key = storage_object.object_key
            try:
                self.storage_service.delete_object(original_key)
                deleted_from_minio += 1
            except Exception:
                # The database key is still retired so a re-upload can use the original object key.
                pass
            storage_object.metadata_json = {
                **(storage_object.metadata_json or {}),
                "deleted_original_object_key": original_key,
                "deleted_with_case_id": str(case.id),
            }
            storage_object.object_key = f"__deleted__/{case.id}/{storage_object.id}/{original_key}"
            storage_object.is_deleted = True
            storage_object.deleted_at = now

        if cancelled_status is not None:
            for assignment in self._assignments_for_case(case.id):
                if assignment.status.code not in {"APPROVED", "REJECTED", "CANCELLED"}:
                    assignment.status_id = cancelled_status.id
                    assignment.cancelled_at = now
                    assignment.cancellation_reason = "Case deleted by admin"

        self._audit("CASE_DELETED", "Case", case.id, user, case_id=case.id)
        self.db.commit()
        return {"status": "deleted", "case_id": str(case.id), "minio_objects_deleted": str(deleted_from_minio)}

    def list_expert_sessions(self, *, page: int, page_size: int) -> PaginatedAdminExpertSessionsRead:
        assignments = list(
            self.db.scalars(
                select(Assignment)
                .options(
                    selectinload(Assignment.status),
                    selectinload(Assignment.study_arm),
                    selectinload(Assignment.user).selectinload(User.role),
                    selectinload(Assignment.case),
                )
                .order_by(Assignment.assigned_at.desc())
            )
        )
        grouped: dict[str, list[Assignment]] = {}
        for assignment in assignments:
            session_id = (assignment.metadata_json or {}).get("expert_session_id")
            if session_id:
                grouped.setdefault(str(session_id), []).append(assignment)

        sessions = [self._expert_session_read(session_id, rows) for session_id, rows in grouped.items()]
        sessions.sort(key=lambda item: item.started_at, reverse=True)
        total = len(sessions)
        start = (max(page, 1) - 1) * max(page_size, 1)
        end = start + max(min(page_size, 100), 1)
        return PaginatedAdminExpertSessionsRead(items=sessions[start:end], total=total, page=page, page_size=page_size)

    def list_assignments(
        self,
        *,
        status_code: str | None,
        expert_id: UUID | None,
        case_id: UUID | None,
        study_arm: str | None,
        dataset_source: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[AdminAssignmentRead], int]:
        assignments, total = self._list_assignments_raw(
            status_code=status_code,
            expert_id=expert_id,
            case_id=case_id,
            study_arm=study_arm,
            dataset_source=dataset_source,
            page=page,
            page_size=page_size,
        )
        return [self._assignment_read(assignment) for assignment in assignments], total

    def create_assignment(self, payload: AdminAssignmentCreateRequest, user: User) -> AdminAssignmentRead:
        case = self.case_repository.get(payload.case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        readiness = self.get_case_readiness(case)
        if not readiness.is_ready_for_assignment:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Case is not ready: {', '.join(readiness.missing_items)}")
        target_user = self.db.get(User, payload.user_id)
        if target_user is None or target_user.role.code not in {"EXPERT", "AI_POWERED_EXPERT"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected user must be an expert")
        expected_arm = "AI_ASSISTED" if target_user.role.code == "AI_POWERED_EXPERT" else "MANUAL_ONLY"
        if payload.study_arm != expected_arm:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{target_user.role.code} requires {expected_arm}")
        assigned_status = self.lookup_repository.assignment_status_by_code("ASSIGNED")
        study_arm_row = self.lookup_repository.study_arm_by_code(payload.study_arm)
        case_status = self.lookup_repository.case_status_by_code("ASSIGNED")
        if assigned_status is None or study_arm_row is None or case_status is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Required lookup missing")

        assignment = Assignment(
            case_id=case.id,
            user_id=target_user.id,
            study_arm_id=study_arm_row.id,
            status_id=assigned_status.id,
            assigned_by=user.id,
            blinded_to_ai=payload.study_arm == "MANUAL_ONLY",
            blinded_to_ground_truth=True,
            due_at=payload.due_at,
            metadata_json={"notes": payload.notes} if payload.notes else {},
        )
        case.status_id = case_status.id
        try:
            self.assignment_repository.create(assignment)
            self._audit("ASSIGNMENT_CREATED", "Assignment", assignment.id, user, case_id=case.id, assignment_id=assignment.id)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active assignment already exists for this expert/case/study arm") from exc
        created = self._get_assignment_or_404(assignment.id)
        return self._assignment_read(created)

    def get_assignment_detail(self, assignment_id: UUID) -> AdminAssignmentRead:
        return self._assignment_read(self._get_assignment_or_404(assignment_id))

    def cancel_assignment(self, assignment_id: UUID, user: User) -> AdminAssignmentRead:
        assignment = self._get_assignment_or_404(assignment_id)
        status_row = self.lookup_repository.assignment_status_by_code("CANCELLED")
        if status_row is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Status lookup missing")
        assignment.status_id = status_row.id
        assignment.cancelled_at = datetime.now(timezone.utc)
        self._audit("ASSIGNMENT_CANCELLED", "Assignment", assignment.id, user, case_id=assignment.case_id, assignment_id=assignment.id)
        self.db.commit()
        return self._assignment_read(self._get_assignment_or_404(assignment_id))

    def approve_assignment(self, assignment_id: UUID, user: User) -> AdminAssignmentRead:
        assignment = self._get_assignment_or_404(assignment_id)
        status_row = self.lookup_repository.assignment_status_by_code("APPROVED")
        completed_case_status = self.lookup_repository.case_status_by_code("COMPLETED")
        if status_row is None or completed_case_status is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Status lookup missing")
        assignment.status_id = status_row.id
        assignment.approved_at = datetime.now(timezone.utc)
        active = self._assignments_for_case(assignment.case_id)
        if all(item.status.code in {"APPROVED", "CANCELLED"} for item in active):
            assignment.case.status_id = completed_case_status.id
        self._audit("ASSIGNMENT_APPROVED", "Assignment", assignment.id, user, case_id=assignment.case_id, assignment_id=assignment.id)
        self.db.commit()
        return self._assignment_read(self._get_assignment_or_404(assignment_id))

    def reject_assignment(self, assignment_id: UUID, user: User, feedback: str | None = None) -> AdminAssignmentRead:
        assignment = self._get_assignment_or_404(assignment_id)
        status_row = self.lookup_repository.assignment_status_by_code("REJECTED")
        if status_row is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Status lookup missing")
        assignment.status_id = status_row.id
        assignment.metadata_json = {**(assignment.metadata_json or {}), "rejection_feedback": feedback}
        self._audit("ASSIGNMENT_REJECTED", "Assignment", assignment.id, user, case_id=assignment.case_id, assignment_id=assignment.id)
        self.db.commit()
        return self._assignment_read(self._get_assignment_or_404(assignment_id))

    def list_experts(self) -> list[ExpertUserRead]:
        users = self.db.scalars(
            select(User)
            .where(User.deleted_at.is_(None), User.role.has(code="EXPERT") | User.role.has(code="AI_POWERED_EXPERT"))
            .order_by(User.full_name)
        )
        return [ExpertUserRead(id=user.id, email=user.email, full_name=user.full_name, role=user.role.code) for user in users]

    def get_case_readiness(self, case: Case) -> CaseReadinessRead:
        modalities = {case_file.modality_type.code for case_file in case.files if not case_file.storage_object.is_deleted}
        active_gt = self.segmentation_repository.active_reference_for_case(case.id)
        missing: list[str] = []
        if "FLAIR" not in modalities:
            missing.append("Missing FLAIR")
        if "T1CE" not in modalities:
            missing.append("Missing T1CE")
        if active_gt is None:
            missing.append("Missing ground truth segmentation")
        if case.ground_truth_tumor_type_id is None:
            missing.append("Missing ground truth tumor type")
        if case.ground_truth_grade_id is None:
            missing.append("Missing ground truth WHO grade")
        return CaseReadinessRead(
            has_flair="FLAIR" in modalities,
            has_t1ce="T1CE" in modalities,
            has_active_ground_truth_segmentation=active_gt is not None,
            has_ground_truth_tumor_type=case.ground_truth_tumor_type_id is not None,
            has_ground_truth_grade=case.ground_truth_grade_id is not None,
            is_ready_for_assignment=not missing,
            missing_items=missing,
        )

    def _create_case(self, patient_id: str, dataset_name: str, tumor_type_id: int, who_grade_id: int, notes: str | None, user: User) -> Case:
        ready = self.lookup_repository.case_status_by_code("READY")
        if ready is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Case status lookup missing")
        return self.case_repository.create(
            Case(
                case_code=patient_id,
                patient_anonymized_id=patient_id,
                dataset_source=dataset_name,
                status_id=ready.id,
                ground_truth_tumor_type_id=tumor_type_id,
                ground_truth_grade_id=who_grade_id,
                notes=notes,
                created_by=user.id,
                metadata_json={"upload_source": "admin_patient_upload"},
            )
        )

    def _update_case_metadata(
        self,
        case: Case,
        tumor_type_id: int | None,
        who_grade_id: int | None,
        notes: str | None,
        status_code: str | None,
    ) -> None:
        if tumor_type_id is not None:
            if self.lookup_repository.tumor_type(tumor_type_id) is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tumor type")
            case.ground_truth_tumor_type_id = tumor_type_id
        if who_grade_id is not None:
            if self.lookup_repository.who_grade(who_grade_id) is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid WHO grade")
            case.ground_truth_grade_id = who_grade_id
        if notes is not None:
            case.notes = notes
        if status_code is not None:
            status_row = self.lookup_repository.case_status_by_code(status_code)
            if status_row is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid case status")
            case.status_id = status_row.id
        self.db.flush()

    def _create_case_file(self, case: Case, storage_object: StorageObject, detection) -> CaseFile:
        modality = self.lookup_repository.modality_by_code(detection.modality)
        if modality is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Modality lookup missing")
        case_file = CaseFile(
            case_id=case.id,
            modality_type_id=modality.id,
            storage_object_id=storage_object.id,
            file_role=detection.file_role,
            is_primary=detection.modality in {"FLAIR", "T1CE"} and not detection.is_registered,
            is_registered=detection.is_registered,
            metadata_json={"detected_from_filename": True},
        )
        return self.case_repository.add_case_file(case_file)

    def _register_active_ground_truth(self, case: Case, storage_object: StorageObject, user: User) -> None:
        source_type = self.lookup_repository.segmentation_source_by_code("IMPORTED_GT")
        if source_type is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Segmentation source lookup missing")
        existing = self.segmentation_repository.active_reference_for_case(case.id)
        if existing is not None and existing.storage_object_id == storage_object.id:
            return
        self.segmentation_repository.deactivate_active_reference_for_case(case.id)
        segmentation = self.segmentation_repository.create(
            SegmentationVersion(
                case_id=case.id,
                source_type_id=source_type.id,
                storage_object_id=storage_object.id,
                version_number=1,
                label_schema_json={"0": "background", "1": "tumor"},
                is_reference=True,
                is_active_reference=True,
                is_approved=True,
                approved_by=user.id,
                approved_at=datetime.now(timezone.utc),
                save_reason="ground_truth_import",
                metadata_json={"TODO": "Verify segmentation label schema during NIfTI processing integration."},
            )
        )
        self._audit(
            "GROUND_TRUTH_REGISTERED",
            "SegmentationVersion",
            segmentation.id,
            user,
            case_id=case.id,
            metadata={"storage_object_id": str(storage_object.id)},
        )

    def _case_list_item(self, case: Case) -> AdminCaseListItemRead:
        assignments = self._assignments_for_case(case.id)
        completed = sum(1 for item in assignments if item.status.code in {"APPROVED", "COMPLETED"})
        return AdminCaseListItemRead(
            id=case.id,
            case_code=case.case_code,
            patient_anonymized_id=case.patient_anonymized_id,
            dataset_source=case.dataset_source,
            ground_truth_tumor_type=case.ground_truth_tumor_type.name if case.ground_truth_tumor_type else None,
            ground_truth_grade=case.ground_truth_grade.name if case.ground_truth_grade else None,
            uploaded_file_count=sum(1 for case_file in case.files if not case_file.storage_object.is_deleted),
            assignment_count=len(assignments),
            completed_assignment_count=completed,
            status=case.status.code,
            created_at=case.created_at,
            readiness=self.get_case_readiness(case),
        )

    def _case_detail(self, case: Case) -> AdminCaseDetailRead:
        active = self.segmentation_repository.active_reference_for_case(case.id)
        base = self._case_list_item(case)
        return AdminCaseDetailRead(
            **base.model_dump(),
            notes=case.notes,
            files=[self._case_file_read(case_file, active) for case_file in case.files if not case_file.storage_object.is_deleted],
            active_ground_truth=self._active_ground_truth_read(case.id),
            assignments=[self._assignment_read(assignment) for assignment in self._assignments_for_case(case.id)],
        )

    def _case_file_read(self, case_file: CaseFile, active: SegmentationVersion | None) -> AdminCaseFileRead:
        storage_object = case_file.storage_object
        return AdminCaseFileRead(
            id=case_file.id,
            storage_object_id=storage_object.id,
            modality=case_file.modality_type.code,
            file_role=case_file.file_role,
            is_registered=case_file.is_registered,
            is_primary=case_file.is_primary,
            object_key=storage_object.object_key,
            original_filename=storage_object.original_filename,
            file_size_bytes=storage_object.file_size_bytes,
            created_at=case_file.created_at,
            is_active_ground_truth=active is not None and active.storage_object_id == storage_object.id,
        )

    def _active_ground_truth_read(self, case_id: UUID) -> ActiveGroundTruthRead | None:
        active = self.segmentation_repository.active_reference_for_case(case_id)
        if active is None:
            return None
        return ActiveGroundTruthRead(
            segmentation_version_id=active.id,
            storage_object_id=active.storage_object_id,
            object_key=active.storage_object.object_key,
            original_filename=active.storage_object.original_filename,
        )

    def _assignment_read(self, assignment: Assignment) -> AdminAssignmentRead:
        return AdminAssignmentRead(
            assignment_id=assignment.id,
            case_id=assignment.case_id,
            case_code=assignment.case.case_code,
            dataset_source=assignment.case.dataset_source,
            expert_user_id=assignment.user_id,
            expert_name=assignment.user.full_name,
            expert_email=assignment.user.email,
            expert_role=assignment.user.role.code,
            study_arm=assignment.study_arm.code,
            status=assignment.status.code,
            assigned_at=assignment.assigned_at,
            started_at=assignment.started_at,
            submitted_at=assignment.submitted_at,
            due_at=assignment.due_at,
        )

    def _expert_session_read(self, session_id: str, assignments: list[Assignment]) -> AdminExpertSessionRead:
        ordered = sorted(assignments, key=lambda item: int((item.metadata_json or {}).get("session_order_index") or 0))
        first = ordered[0]
        metadata = first.metadata_json or {}
        assignment_ids = [item.id for item in ordered]
        dice_values = list(
            self.db.scalars(
                select(SegmentationMetric.dice_score).where(
                    SegmentationMetric.assignment_id.in_(assignment_ids),
                    SegmentationMetric.dice_score.is_not(None),
                )
            )
        )
        iou_values = list(
            self.db.scalars(
                select(SegmentationMetric.iou_score).where(
                    SegmentationMetric.assignment_id.in_(assignment_ids),
                    SegmentationMetric.iou_score.is_not(None),
                )
            )
        )
        precision_values = list(
            self.db.scalars(
                select(SegmentationMetric.precision_score).where(
                    SegmentationMetric.assignment_id.in_(assignment_ids),
                    SegmentationMetric.precision_score.is_not(None),
                )
            )
        )
        recall_values = list(
            self.db.scalars(
                select(SegmentationMetric.recall_score).where(
                    SegmentationMetric.assignment_id.in_(assignment_ids),
                    SegmentationMetric.recall_score.is_not(None),
                )
            )
        )
        classification_values = list(
            self.db.scalars(
                select(DiagnosticMetric.classification_correct).where(
                    DiagnosticMetric.assignment_id.in_(assignment_ids),
                    DiagnosticMetric.classification_correct.is_not(None),
                )
            )
        )
        grade_values = list(
            self.db.scalars(
                select(DiagnosticMetric.grading_correct).where(
                    DiagnosticMetric.assignment_id.in_(assignment_ids),
                    DiagnosticMetric.grading_correct.is_not(None),
                )
            )
        )
        grade_error_values = list(
            self.db.scalars(
                select(DiagnosticMetric.grade_absolute_error).where(
                    DiagnosticMetric.assignment_id.in_(assignment_ids),
                    DiagnosticMetric.grade_absolute_error.is_not(None),
                )
            )
        )
        elapsed_values = list(
            self.db.scalars(
                select(TimeEfficiencyMetric.total_elapsed_seconds).where(
                    TimeEfficiencyMetric.assignment_id.in_(assignment_ids),
                    TimeEfficiencyMetric.total_elapsed_seconds.is_not(None),
                )
            )
        )
        avg_time_per_slice_values = [
            float(item.metadata_json.get("average_time_per_slice_seconds"))
            for item in self.db.scalars(
                select(TimeEfficiencyMetric).where(
                    TimeEfficiencyMetric.assignment_id.in_(assignment_ids),
                    TimeEfficiencyMetric.metadata_json["average_time_per_slice_seconds"].astext.is_not(None),
                )
            )
            if item.metadata_json.get("average_time_per_slice_seconds") is not None
        ]
        raw_indices = metadata.get("annotation_slice_indices")
        if isinstance(raw_indices, list) and raw_indices:
            slice_indices = [int(value) for value in raw_indices]
        else:
            slice_indices = []
        return AdminExpertSessionRead(
            session_id=session_id,
            session_name=str(metadata.get("expert_session_name") or "Annotation Session"),
            expert_user_id=first.user_id,
            expert_name=first.user.full_name,
            expert_email=first.user.email,
            expert_role=first.user.role.code,
            study_arm=first.study_arm.code,
            slice_start=int(metadata.get("annotation_slice_start") or 0),
            slice_end=int(metadata.get("annotation_slice_end") or 0),
            slice_indices=slice_indices,
            started_at=first.assigned_at,
            total_cases=len(ordered),
            submitted_cases=sum(1 for item in ordered if item.status.code in {"SUBMITTED", "APPROVED"}),
            average_dice_score=float(sum(dice_values) / len(dice_values)) if dice_values else None,
            average_iou_score=float(sum(iou_values) / len(iou_values)) if iou_values else None,
            average_precision_score=float(sum(precision_values) / len(precision_values)) if precision_values else None,
            average_recall_score=float(sum(recall_values) / len(recall_values)) if recall_values else None,
            classification_accuracy=float(sum(1 for value in classification_values if value) / len(classification_values)) if classification_values else None,
            grade_accuracy=float(sum(1 for value in grade_values if value) / len(grade_values)) if grade_values else None,
            average_grade_absolute_error=float(sum(grade_error_values) / len(grade_error_values)) if grade_error_values else None,
            total_time_seconds=int(sum(elapsed_values)) if elapsed_values else None,
            average_time_per_case_seconds=float(sum(elapsed_values) / len(elapsed_values)) if elapsed_values else None,
            average_time_per_slice_seconds=float(sum(avg_time_per_slice_values) / len(avg_time_per_slice_values)) if avg_time_per_slice_values else None,
            cases=[
                AdminExpertSessionCaseRead(
                    case_id=assignment.case_id,
                    case_code=assignment.case.case_code,
                    assignment_id=assignment.id,
                    status=assignment.status.code,
                    order_index=int((assignment.metadata_json or {}).get("session_order_index") or index),
                )
                for index, assignment in enumerate(ordered, start=1)
            ],
        )

    def _list_assignments_raw(
        self,
        *,
        status_code: str | None = None,
        expert_id: UUID | None = None,
        case_id: UUID | None = None,
        study_arm: str | None = None,
        dataset_source: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Assignment], int]:
        stmt = select(Assignment).options(
            selectinload(Assignment.status),
            selectinload(Assignment.study_arm),
            selectinload(Assignment.user).selectinload(User.role),
            selectinload(Assignment.case).selectinload(Case.status),
        )
        if status_code:
            stmt = stmt.where(Assignment.status.has(code=status_code))
        if expert_id:
            stmt = stmt.where(Assignment.user_id == expert_id)
        if case_id:
            stmt = stmt.where(Assignment.case_id == case_id)
        if study_arm:
            stmt = stmt.where(Assignment.study_arm.has(code=study_arm))
        if dataset_source:
            stmt = stmt.where(Assignment.case.has(dataset_source=dataset_source))
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            self.db.scalars(
                stmt.order_by(Assignment.assigned_at.desc())
                .offset((max(page, 1) - 1) * max(page_size, 1))
                .limit(max(min(page_size, 100), 1))
            )
        )
        return rows, int(total)

    def _get_assignment_or_404(self, assignment_id: UUID) -> Assignment:
        assignment = self.db.scalar(
            select(Assignment)
            .options(
                selectinload(Assignment.status),
                selectinload(Assignment.study_arm),
                selectinload(Assignment.user).selectinload(User.role),
                selectinload(Assignment.case).selectinload(Case.status),
            )
            .where(Assignment.id == assignment_id)
        )
        if assignment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
        return assignment

    def _assignments_for_case(self, case_id: UUID) -> list[Assignment]:
        return list(
            self.db.scalars(
                select(Assignment)
                .options(
                    selectinload(Assignment.status),
                    selectinload(Assignment.study_arm),
                    selectinload(Assignment.user).selectinload(User.role),
                    selectinload(Assignment.case),
                )
                .where(Assignment.case_id == case_id)
                .order_by(Assignment.assigned_at.desc())
            )
        )

    def _assignment_count(self, status_code: str) -> int:
        return int(
            self.db.scalar(
                select(func.count(Assignment.id))
                .join(AssignmentStatus, Assignment.status_id == AssignmentStatus.id)
                .where(AssignmentStatus.code == status_code)
            )
            or 0
        )

    def _user_count(self, role_code: str) -> int:
        return int(self.db.scalar(select(func.count(User.id)).where(User.role.has(code=role_code), User.deleted_at.is_(None))) or 0)

    def _validate_lookup_ids(self, tumor_type_id: int, who_grade_id: int) -> None:
        if self.lookup_repository.tumor_type(tumor_type_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tumor type")
        if self.lookup_repository.who_grade(who_grade_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid WHO grade")

    @staticmethod
    def _safe_part(value: str, field_name: str) -> str:
        try:
            return sanitize_path_part(value, field_name)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    def _audit(
        self,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        user: User,
        *,
        case_id: UUID | None = None,
        assignment_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                actor_user_id=user.id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                case_id=case_id,
                assignment_id=assignment_id,
                metadata_json=metadata or {},
            )
        )
