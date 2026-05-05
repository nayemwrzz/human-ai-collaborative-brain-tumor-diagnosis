from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.metrics import MetricResultRead


class InteractionCounts(BaseModel):
    brush_draw_count: int = Field(default=0, serialization_alias="brushDrawCount")
    erase_count: int = Field(default=0, serialization_alias="eraseCount")
    undo_count: int = Field(default=0, serialization_alias="undoCount")
    redo_count: int = Field(default=0, serialization_alias="redoCount")
    save_count: int = Field(default=0, serialization_alias="saveCount")


class AnnotationStartResponse(BaseModel):
    assignment_id: str = Field(serialization_alias="assignmentId")
    session_id: UUID = Field(serialization_alias="sessionId")
    started_at: datetime = Field(serialization_alias="startedAt")
    draft_segmentation_object_key: str | None = Field(default=None, serialization_alias="draftSegmentationObjectKey")


class AnnotationDraftResponse(BaseModel):
    assignment_id: str = Field(serialization_alias="assignmentId")
    session_id: UUID = Field(serialization_alias="sessionId")
    saved_at: datetime = Field(serialization_alias="savedAt")
    draft_segmentation_object_key: str = Field(serialization_alias="draftSegmentationObjectKey")
    segmentation_version_id: UUID = Field(serialization_alias="segmentationVersionId")


class DiagnosticReviewRead(BaseModel):
    id: UUID
    assignment_id: UUID
    case_id: UUID
    user_id: UUID
    expert_final_tumor_type_id: int
    expert_final_grade_id: int
    notes: str | None = None
    is_final: bool
    created_at: datetime


class AnnotationSubmitResponse(BaseModel):
    assignment_id: str = Field(serialization_alias="assignmentId")
    case_id: str = Field(serialization_alias="caseId")
    status: str
    submitted_at: datetime = Field(serialization_alias="submittedAt")
    final_segmentation_object_key: str = Field(serialization_alias="finalSegmentationObjectKey")
    segmentation_version_id: UUID = Field(serialization_alias="segmentationVersionId")
    diagnostic_review_id: UUID = Field(serialization_alias="diagnosticReviewId")
    metrics: MetricResultRead | None = None
