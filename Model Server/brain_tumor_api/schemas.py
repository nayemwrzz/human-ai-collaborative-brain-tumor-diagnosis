from typing import Optional

from pydantic import BaseModel


class SlicePrediction(BaseModel):
    slice_number: int
    z_index: int
    predicted_class: str
    confidence: float
    class_probabilities: dict[str, float]


class ClassificationResult(BaseModel):
    request_id: str
    patient_id: Optional[str] = None
    predicted_class: str
    confidence: float
    class_probabilities: dict[str, float]
    slice_predictions: list[SlicePrediction]
    processing_time_seconds: float
    tta_rounds_used: int


class GradingResult(BaseModel):
    request_id: str
    patient_id: Optional[str] = None
    predicted_class: str
    confidence: float
    class_probabilities: dict[str, float]
    slice_predictions: list[SlicePrediction]
    processing_time_seconds: float
    tta_rounds_used: int


class SegmentationResult(BaseModel):
    request_id: str
    patient_id: Optional[str] = None
    mask_png_base64: str
    nifti_segmentation_base64: str
    original_shape: tuple[int, int, int]
    segmented_slices: list[int]
    region_stats: dict[str, dict]
    processing_time_seconds: float
    num_slices_segmented: int


class FullDiagnosticResult(BaseModel):
    request_id: str
    patient_id: Optional[str] = None
    classification: ClassificationResult
    grading: GradingResult
    segmentation: SegmentationResult
    processing_time_seconds: float
