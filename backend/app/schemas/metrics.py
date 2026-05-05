from uuid import UUID

from pydantic import BaseModel, Field


class PerSliceDiceRead(BaseModel):
    slice_index: int = Field(serialization_alias="sliceIndex")
    dice_score: float = Field(serialization_alias="diceScore")
    both_empty: bool = Field(serialization_alias="bothEmpty")
    expert_positive_voxels: int = Field(serialization_alias="expertPositiveVoxels")
    ground_truth_positive_voxels: int = Field(serialization_alias="groundTruthPositiveVoxels")


class MetricResultRead(BaseModel):
    assignment_id: str = Field(serialization_alias="assignmentId")
    dice_score: float | None = Field(default=None, serialization_alias="diceScore")
    iou_score: float | None = Field(default=None, serialization_alias="iouScore")
    precision_score: float | None = Field(default=None, serialization_alias="precisionScore")
    recall_score: float | None = Field(default=None, serialization_alias="recallScore")
    volume_difference: float | None = Field(default=None, serialization_alias="volumeDifference")
    classification_correct: bool | None = Field(default=None, serialization_alias="classificationCorrect")
    grade_correct: bool | None = Field(default=None, serialization_alias="gradeCorrect")
    grade_absolute_error: int | None = Field(default=None, serialization_alias="gradeAbsoluteError")
    total_time_seconds: float | None = Field(default=None, serialization_alias="totalTimeSeconds")
    average_time_per_slice_seconds: float | None = Field(default=None, serialization_alias="averageTimePerSliceSeconds")
    per_slice_dice: list[PerSliceDiceRead] = Field(default_factory=list, serialization_alias="perSliceDice")
    segmentation_metric_id: UUID | None = Field(default=None, serialization_alias="segmentationMetricId")
    diagnostic_metric_id: UUID | None = Field(default=None, serialization_alias="diagnosticMetricId")


class ExpertSummaryRead(BaseModel):
    user_id: str = Field(serialization_alias="userId")
    total_submitted_assignments: int = Field(serialization_alias="totalSubmittedAssignments")
    average_dice_score: float | None = Field(default=None, serialization_alias="averageDiceScore")
    classification_accuracy: float | None = Field(default=None, serialization_alias="classificationAccuracy")
    grade_accuracy: float | None = Field(default=None, serialization_alias="gradeAccuracy")
    average_total_time: float | None = Field(default=None, serialization_alias="averageTotalTime")
    average_brush_count: float | None = Field(default=None, serialization_alias="averageBrushCount")
    average_erase_count: float | None = Field(default=None, serialization_alias="averageEraseCount")
