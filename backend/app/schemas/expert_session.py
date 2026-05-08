from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExpertQueueCaseRead(BaseModel):
    case_id: UUID = Field(serialization_alias="caseId")
    case_code: str = Field(serialization_alias="caseCode")
    patient_anonymized_id: str | None = Field(default=None, serialization_alias="patientAnonymizedId")
    dataset_source: str | None = Field(default=None, serialization_alias="datasetSource")
    available_modalities: list[str] = Field(serialization_alias="availableModalities")
    is_ready_for_annotation: bool = Field(serialization_alias="isReadyForAnnotation")
    already_completed_by_expert: bool = Field(serialization_alias="alreadyCompletedByExpert")


class ExpertSessionStartRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    session_name: str = Field(alias="sessionName", serialization_alias="sessionName")
    case_ids: list[UUID] = Field(alias="caseIds", serialization_alias="caseIds")
    slice_start: int | None = Field(default=None, alias="sliceStart", serialization_alias="sliceStart")
    slice_end: int | None = Field(default=None, alias="sliceEnd", serialization_alias="sliceEnd")
    slice_indices: list[int] | None = Field(default=None, alias="sliceIndices", serialization_alias="sliceIndices")


class ExpertSessionCaseRead(BaseModel):
    case_id: UUID = Field(serialization_alias="caseId")
    case_code: str = Field(serialization_alias="caseCode")
    assignment_id: UUID = Field(serialization_alias="assignmentId")
    status: str
    order_index: int = Field(serialization_alias="orderIndex")
    read_only: bool = Field(default=False, serialization_alias="readOnly")
    total_time_seconds: float | None = Field(default=None, serialization_alias="totalTimeSeconds")
    average_time_per_slice_seconds: float | None = Field(default=None, serialization_alias="averageTimePerSliceSeconds")
    dice_score: float | None = Field(default=None, serialization_alias="diceScore")
    iou_score: float | None = Field(default=None, serialization_alias="iouScore")
    precision_score: float | None = Field(default=None, serialization_alias="precisionScore")
    recall_score: float | None = Field(default=None, serialization_alias="recallScore")
    classification_correct: bool | None = Field(default=None, serialization_alias="classificationCorrect")
    grade_correct: bool | None = Field(default=None, serialization_alias="gradeCorrect")
    grade_absolute_error: int | None = Field(default=None, serialization_alias="gradeAbsoluteError")
    ai_dice_score: float | None = Field(default=None, serialization_alias="aiDiceScore")
    reviewed_dice_score: float | None = Field(default=None, serialization_alias="reviewedDiceScore")
    dice_improvement: float | None = Field(default=None, serialization_alias="diceImprovement")
    ai_iou_score: float | None = Field(default=None, serialization_alias="aiIouScore")
    reviewed_iou_score: float | None = Field(default=None, serialization_alias="reviewedIouScore")
    iou_improvement: float | None = Field(default=None, serialization_alias="iouImprovement")
    ai_classification_correct: bool | None = Field(default=None, serialization_alias="aiClassificationCorrect")
    ai_grade_correct: bool | None = Field(default=None, serialization_alias="aiGradeCorrect")


class ExpertSessionSummaryRead(BaseModel):
    session_id: UUID = Field(serialization_alias="sessionId")
    session_name: str = Field(serialization_alias="sessionName")
    expert_id: UUID = Field(serialization_alias="expertId")
    study_arm: str = Field(serialization_alias="studyArm")
    status: str
    total_cases: int = Field(serialization_alias="totalCases")
    submitted_cases: int = Field(serialization_alias="submittedCases")
    progress_text: str = Field(serialization_alias="progressText")
    avg_dice: float | None = Field(default=None, serialization_alias="avgDice")
    avg_iou: float | None = Field(default=None, serialization_alias="avgIou")
    avg_precision: float | None = Field(default=None, serialization_alias="avgPrecision")
    avg_recall: float | None = Field(default=None, serialization_alias="avgRecall")
    classification_accuracy: float | None = Field(default=None, serialization_alias="classificationAccuracy")
    grade_accuracy: float | None = Field(default=None, serialization_alias="gradeAccuracy")
    avg_grade_absolute_error: float | None = Field(default=None, serialization_alias="avgGradeAbsoluteError")
    total_session_time_seconds: float | None = Field(default=None, serialization_alias="totalSessionTimeSeconds")
    avg_time_per_case_seconds: float | None = Field(default=None, serialization_alias="avgTimePerCaseSeconds")
    avg_time_per_slice_seconds: float | None = Field(default=None, serialization_alias="avgTimePerSliceSeconds")
    avg_ai_dice: float | None = Field(default=None, serialization_alias="avgAiDice")
    avg_reviewed_dice: float | None = Field(default=None, serialization_alias="avgReviewedDice")
    avg_dice_improvement: float | None = Field(default=None, serialization_alias="avgDiceImprovement")
    avg_ai_iou: float | None = Field(default=None, serialization_alias="avgAiIou")
    avg_reviewed_iou: float | None = Field(default=None, serialization_alias="avgReviewedIou")
    avg_iou_improvement: float | None = Field(default=None, serialization_alias="avgIouImprovement")
    ai_classification_accuracy: float | None = Field(default=None, serialization_alias="aiClassificationAccuracy")
    ai_grade_accuracy: float | None = Field(default=None, serialization_alias="aiGradeAccuracy")
    started_at: datetime = Field(serialization_alias="startedAt")


class ExpertSessionRead(BaseModel):
    session_id: UUID = Field(serialization_alias="sessionId")
    session_name: str = Field(serialization_alias="sessionName")
    study_arm: str = Field(serialization_alias="studyArm")
    slice_start: int = Field(serialization_alias="sliceStart")
    slice_end: int = Field(serialization_alias="sliceEnd")
    slice_indices: list[int] = Field(serialization_alias="sliceIndices")
    started_at: datetime = Field(serialization_alias="startedAt")
    cases: list[ExpertSessionCaseRead]


class ExpertSessionDetailRead(ExpertSessionRead):
    summary: ExpertSessionSummaryRead
