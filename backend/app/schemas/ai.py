from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.metrics import MetricResultRead


class AiStatusRead(BaseModel):
    api_available: bool = Field(serialization_alias="apiAvailable")
    health: dict | None = None
    models: dict | None = None
    error: str | None = None


class RunAiRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    slice_start: int | None = Field(default=None, alias="sliceStart", serialization_alias="sliceStart")
    slice_end: int | None = Field(default=None, alias="sliceEnd", serialization_alias="sliceEnd")
    slice_indices: list[int] | None = Field(default=None, alias="sliceIndices", serialization_alias="sliceIndices")
    force_rerun: bool = Field(default=False, alias="forceRerun", serialization_alias="forceRerun")


class AiPredictionRead(BaseModel):
    predicted_label: str | None = Field(default=None, serialization_alias="predictedLabel")
    confidence: float | None = None
    probabilities: dict = Field(default_factory=dict)
    tumor_type_id: int | None = Field(default=None, serialization_alias="tumorTypeId")
    who_grade_id: int | None = Field(default=None, serialization_alias="whoGradeId")


class AiSegmentationRead(BaseModel):
    storage_object_id: UUID = Field(serialization_alias="storageObjectId")
    segmentation_version_id: UUID = Field(serialization_alias="segmentationVersionId")
    download_url: str = Field(serialization_alias="downloadUrl")
    slice_start: int = Field(serialization_alias="sliceStart")
    slice_end: int = Field(serialization_alias="sliceEnd")
    slice_indices: list[int] = Field(serialization_alias="sliceIndices")


class AiResultRead(BaseModel):
    ai_run_id: UUID = Field(serialization_alias="aiRunId")
    status: str
    classification: AiPredictionRead | None = None
    grading: AiPredictionRead | None = None
    segmentation: AiSegmentationRead | None = None
    ai_metrics: MetricResultRead | None = Field(default=None, serialization_alias="aiMetrics")
    error_message: str | None = Field(default=None, serialization_alias="errorMessage")
    processing_time_seconds: float | None = Field(default=None, serialization_alias="processingTimeSeconds")
