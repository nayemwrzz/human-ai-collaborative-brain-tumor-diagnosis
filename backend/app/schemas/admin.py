from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CaseReadinessRead(BaseModel):
    has_flair: bool = Field(serialization_alias="hasFlair")
    has_t1ce: bool = Field(serialization_alias="hasT1ce")
    has_active_ground_truth_segmentation: bool = Field(serialization_alias="hasActiveGroundTruthSegmentation")
    has_ground_truth_tumor_type: bool = Field(serialization_alias="hasGroundTruthTumorType")
    has_ground_truth_grade: bool = Field(serialization_alias="hasGroundTruthGrade")
    is_ready_for_assignment: bool = Field(serialization_alias="isReadyForAssignment")
    missing_items: list[str] = Field(serialization_alias="missingItems")


class AdminFileDetectionRead(BaseModel):
    filename: str
    modality: str
    file_role: str = Field(serialization_alias="fileRole")
    is_registered: bool = Field(serialization_alias="isRegistered")
    is_ground_truth_candidate: bool = Field(serialization_alias="isGroundTruthCandidate")
    file_size_bytes: int | None = Field(default=None, serialization_alias="fileSizeBytes")
    validation_status: str = Field(serialization_alias="validationStatus")
    object_key: str | None = Field(default=None, serialization_alias="objectKey")


class AdminCaseFileRead(BaseModel):
    id: UUID
    storage_object_id: UUID = Field(serialization_alias="storageObjectId")
    modality: str
    file_role: str = Field(serialization_alias="fileRole")
    is_registered: bool = Field(serialization_alias="isRegistered")
    is_primary: bool = Field(serialization_alias="isPrimary")
    object_key: str = Field(serialization_alias="objectKey")
    original_filename: str | None = Field(default=None, serialization_alias="originalFilename")
    file_size_bytes: int | None = Field(default=None, serialization_alias="fileSizeBytes")
    created_at: datetime = Field(serialization_alias="createdAt")
    is_active_ground_truth: bool = Field(default=False, serialization_alias="isActiveGroundTruth")


class ActiveGroundTruthRead(BaseModel):
    segmentation_version_id: UUID = Field(serialization_alias="segmentationVersionId")
    storage_object_id: UUID = Field(serialization_alias="storageObjectId")
    object_key: str = Field(serialization_alias="objectKey")
    original_filename: str | None = Field(default=None, serialization_alias="originalFilename")


class AdminAssignmentRead(BaseModel):
    assignment_id: UUID = Field(serialization_alias="assignmentId")
    case_id: UUID = Field(serialization_alias="caseId")
    case_code: str = Field(serialization_alias="caseCode")
    dataset_source: str | None = Field(default=None, serialization_alias="datasetSource")
    expert_user_id: UUID = Field(serialization_alias="expertUserId")
    expert_name: str = Field(serialization_alias="expertName")
    expert_email: str = Field(serialization_alias="expertEmail")
    expert_role: str = Field(serialization_alias="expertRole")
    study_arm: str = Field(serialization_alias="studyArm")
    status: str
    assigned_at: datetime = Field(serialization_alias="assignedAt")
    started_at: datetime | None = Field(default=None, serialization_alias="startedAt")
    submitted_at: datetime | None = Field(default=None, serialization_alias="submittedAt")
    due_at: datetime | None = Field(default=None, serialization_alias="dueAt")


class AdminCaseListItemRead(BaseModel):
    id: UUID
    case_code: str = Field(serialization_alias="caseCode")
    patient_anonymized_id: str | None = Field(default=None, serialization_alias="patientAnonymizedId")
    dataset_source: str | None = Field(default=None, serialization_alias="datasetSource")
    ground_truth_tumor_type: str | None = Field(default=None, serialization_alias="groundTruthTumorType")
    ground_truth_grade: str | None = Field(default=None, serialization_alias="groundTruthGrade")
    uploaded_file_count: int = Field(serialization_alias="uploadedFileCount")
    assignment_count: int = Field(serialization_alias="assignmentCount")
    completed_assignment_count: int = Field(serialization_alias="completedAssignmentCount")
    status: str
    created_at: datetime = Field(serialization_alias="createdAt")
    readiness: CaseReadinessRead


class PaginatedAdminCasesRead(BaseModel):
    items: list[AdminCaseListItemRead]
    total: int
    page: int
    page_size: int = Field(serialization_alias="pageSize")


class PaginatedAdminAssignmentsRead(BaseModel):
    items: list[AdminAssignmentRead]
    total: int
    page: int
    page_size: int = Field(serialization_alias="pageSize")


class AdminExpertSessionCaseRead(BaseModel):
    case_id: UUID = Field(serialization_alias="caseId")
    case_code: str = Field(serialization_alias="caseCode")
    assignment_id: UUID = Field(serialization_alias="assignmentId")
    status: str
    order_index: int = Field(serialization_alias="orderIndex")


class AdminExpertSessionRead(BaseModel):
    session_id: str = Field(serialization_alias="sessionId")
    session_name: str = Field(serialization_alias="sessionName")
    expert_user_id: UUID = Field(serialization_alias="expertUserId")
    expert_name: str = Field(serialization_alias="expertName")
    expert_email: str = Field(serialization_alias="expertEmail")
    expert_role: str = Field(serialization_alias="expertRole")
    study_arm: str = Field(serialization_alias="studyArm")
    slice_start: int = Field(serialization_alias="sliceStart")
    slice_end: int = Field(serialization_alias="sliceEnd")
    slice_indices: list[int] = Field(serialization_alias="sliceIndices")
    started_at: datetime = Field(serialization_alias="startedAt")
    total_cases: int = Field(serialization_alias="totalCases")
    submitted_cases: int = Field(serialization_alias="submittedCases")
    average_dice_score: float | None = Field(default=None, serialization_alias="averageDiceScore")
    average_iou_score: float | None = Field(default=None, serialization_alias="averageIouScore")
    average_precision_score: float | None = Field(default=None, serialization_alias="averagePrecisionScore")
    average_recall_score: float | None = Field(default=None, serialization_alias="averageRecallScore")
    classification_accuracy: float | None = Field(default=None, serialization_alias="classificationAccuracy")
    grade_accuracy: float | None = Field(default=None, serialization_alias="gradeAccuracy")
    average_grade_absolute_error: float | None = Field(default=None, serialization_alias="averageGradeAbsoluteError")
    total_time_seconds: int | None = Field(default=None, serialization_alias="totalTimeSeconds")
    average_time_per_case_seconds: float | None = Field(default=None, serialization_alias="averageTimePerCaseSeconds")
    average_time_per_slice_seconds: float | None = Field(default=None, serialization_alias="averageTimePerSliceSeconds")
    cases: list[AdminExpertSessionCaseRead]


class PaginatedAdminExpertSessionsRead(BaseModel):
    items: list[AdminExpertSessionRead]
    total: int
    page: int
    page_size: int = Field(serialization_alias="pageSize")


class AdminCaseDetailRead(AdminCaseListItemRead):
    notes: str | None = None
    files: list[AdminCaseFileRead]
    active_ground_truth: ActiveGroundTruthRead | None = Field(default=None, serialization_alias="activeGroundTruth")
    assignments: list[AdminAssignmentRead]


class PatientUploadResponse(BaseModel):
    case: AdminCaseDetailRead
    uploaded_files: list[AdminCaseFileRead] = Field(serialization_alias="uploadedFiles")
    skipped_files: list[str] = Field(serialization_alias="skippedFiles")
    active_ground_truth: ActiveGroundTruthRead | None = Field(default=None, serialization_alias="activeGroundTruth")
    warnings: list[str]


class AdminCaseUpdateRequest(BaseModel):
    tumor_type_id: int | None = None
    who_grade_id: int | None = None
    notes: str | None = None
    status: str | None = None


class AdminAssignmentCreateRequest(BaseModel):
    case_id: UUID
    user_id: UUID
    study_arm: str
    due_at: datetime | None = None
    notes: str | None = None


class AdminAssignmentActionResponse(BaseModel):
    assignment: AdminAssignmentRead


class AdminDashboardSummaryRead(BaseModel):
    total_cases: int = Field(serialization_alias="totalCases")
    cases_ready_for_assignment: int = Field(serialization_alias="casesReadyForAssignment")
    cases_missing_required_files: int = Field(serialization_alias="casesMissingRequiredFiles")
    total_assignments: int = Field(serialization_alias="totalAssignments")
    assignments_pending: int = Field(serialization_alias="assignmentsPending")
    assignments_in_progress: int = Field(serialization_alias="assignmentsInProgress")
    assignments_submitted: int = Field(serialization_alias="assignmentsSubmitted")
    assignments_completed: int = Field(serialization_alias="assignmentsCompleted")
    total_experts: int = Field(serialization_alias="totalExperts")
    total_ai_powered_experts: int = Field(serialization_alias="totalAiPoweredExperts")
    recent_cases: list[AdminCaseListItemRead] = Field(serialization_alias="recentCases")
    recent_assignments: list[AdminAssignmentRead] = Field(serialization_alias="recentAssignments")


class ExpertUserRead(BaseModel):
    id: UUID
    email: str
    full_name: str = Field(serialization_alias="fullName")
    role: str
