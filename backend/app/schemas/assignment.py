from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.ai import AiResultRead
from app.schemas.case import CaseFileForAssignmentRead, CaseInfoRead
from app.schemas.metrics import MetricResultRead


class AssignmentCreate(BaseModel):
    case_id: UUID
    user_id: UUID
    study_arm: str
    ai_run_id: UUID | None = None
    assignment_batch_code: str | None = None
    case_order_index: int | None = None
    due_at: datetime | None = None


class AssignmentRead(BaseModel):
    assignment_id: str = Field(serialization_alias="assignmentId")
    case_id: str = Field(serialization_alias="caseId")
    expert_user_id: str = Field(serialization_alias="expertUserId")
    anonymized_patient_id: str | None = Field(default=None, serialization_alias="anonymizedPatientId")
    status: str
    assigned_date: datetime = Field(serialization_alias="assignedDate")
    available_modalities: list[str] = Field(serialization_alias="availableModalities")
    files: list[CaseFileForAssignmentRead] = []
    case_info: CaseInfoRead = Field(serialization_alias="caseInfo")
    draft_segmentation_object_key: str | None = Field(default=None, serialization_alias="draftSegmentationObjectKey")
    draft_segmentation_file_id: str | None = Field(default=None, serialization_alias="draftSegmentationFileId")
    draft_segmentation_download_url: str | None = Field(default=None, serialization_alias="draftSegmentationDownloadUrl")
    final_segmentation_object_key: str | None = Field(default=None, serialization_alias="finalSegmentationObjectKey")
    final_segmentation_file_id: str | None = Field(default=None, serialization_alias="finalSegmentationFileId")
    final_segmentation_download_url: str | None = Field(default=None, serialization_alias="finalSegmentationDownloadUrl")
    started_at: datetime | None = Field(default=None, serialization_alias="startedAt")
    submitted_at: datetime | None = Field(default=None, serialization_alias="submittedAt")
    expert_session_id: str | None = Field(default=None, serialization_alias="expertSessionId")
    expert_session_name: str | None = Field(default=None, serialization_alias="expertSessionName")
    annotation_slice_start: int = Field(default=70, serialization_alias="annotationSliceStart")
    annotation_slice_end: int = Field(default=79, serialization_alias="annotationSliceEnd")
    annotation_slice_indices: list[int] = Field(default_factory=list, serialization_alias="annotationSliceIndices")
    read_only: bool = Field(default=False, serialization_alias="readOnly")
    expert_final_tumor_type_id: int | None = Field(default=None, serialization_alias="expertFinalTumorTypeId")
    expert_final_grade_id: int | None = Field(default=None, serialization_alias="expertFinalGradeId")
    expert_notes: str | None = Field(default=None, serialization_alias="expertNotes")
    metrics: MetricResultRead | None = None
    ai_result: AiResultRead | None = Field(default=None, serialization_alias="aiResult")


class AssignmentDetailRead(AssignmentRead):
    ai_outputs: dict | None = None
