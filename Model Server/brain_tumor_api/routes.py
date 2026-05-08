import time
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from .inference import (
    nifti_bytes_to_array,
    run_classification,
    run_grading,
    run_segmentation,
)
from .model_loader import models
from .schemas import (
    ClassificationResult,
    FullDiagnosticResult,
    GradingResult,
    SegmentationResult,
)

router = APIRouter()

FOUR_MODALITY_REQUEST = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["t1_file", "t1ce_file", "t2_file", "flair_file"],
                    "properties": {
                        "t1_file": {
                            "type": "string",
                            "format": "binary",
                            "description": "T1-weighted NIfTI (.nii or .nii.gz)",
                        },
                        "t1ce_file": {
                            "type": "string",
                            "format": "binary",
                            "description": "T1 contrast-enhanced NIfTI",
                        },
                        "t2_file": {
                            "type": "string",
                            "format": "binary",
                            "description": "T2-weighted NIfTI",
                        },
                        "flair_file": {
                            "type": "string",
                            "format": "binary",
                            "description": "FLAIR NIfTI",
                        },
                        "seg_file": {
                            "type": "string",
                            "format": "binary",
                            "description": (
                                "Segmentation mask NIfTI "
                                "(optional - improves slice selection)"
                            ),
                        },
                        "patient_id": {"type": "string"},
                        "tta_rounds": {"type": "integer", "default": 1},
                    },
                }
            }
        },
    }
}

FULL_DIAGNOSTIC_REQUEST = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["t1_file", "t1ce_file", "t2_file", "flair_file"],
                    "properties": {
                        **FOUR_MODALITY_REQUEST["requestBody"]["content"][
                            "multipart/form-data"
                        ]["schema"]["properties"],
                        "slice_numbers": {
                            "type": "string",
                            "description": (
                                "Comma-separated slice indices for segmentation"
                            ),
                        },
                    },
                }
            }
        },
    }
}


async def _read_optional_upload_file(upload: object) -> Optional[bytes]:
    if not upload or isinstance(upload, str):
        return None

    if not getattr(upload, "filename", None):
        return None

    data = await upload.read()
    return data or None


def _required_upload_file(form, field_name: str):
    upload = form.get(field_name)
    if not upload or isinstance(upload, str) or not getattr(upload, "filename", None):
        raise HTTPException(400, f"Missing required file: {field_name}")
    return upload


def _optional_form_string(form, field_name: str) -> Optional[str]:
    value = form.get(field_name)
    if value is None or not isinstance(value, str) or value == "":
        return None
    return value


async def _read_four_modality_volumes(
    t1_file: UploadFile,
    t1ce_file: UploadFile,
    t2_file: UploadFile,
    flair_file: UploadFile,
    seg_bytes: Optional[bytes] = None,
) -> tuple[dict, Optional[object]]:
    volumes = {
        "brain_t1": nifti_bytes_to_array(await t1_file.read()),
        "brain_t1ce": nifti_bytes_to_array(await t1ce_file.read()),
        "brain_t2": nifti_bytes_to_array(await t2_file.read()),
        "brain_flair": nifti_bytes_to_array(await flair_file.read()),
    }
    seg_vol = nifti_bytes_to_array(seg_bytes) if seg_bytes else None
    return volumes, seg_vol


async def _read_four_modality_volumes_from_form(form) -> tuple[dict, Optional[object]]:
    seg_bytes = await _read_optional_upload_file(form.get("seg_file"))
    return await _read_four_modality_volumes(
        _required_upload_file(form, "t1_file"),
        _required_upload_file(form, "t1ce_file"),
        _required_upload_file(form, "t2_file"),
        _required_upload_file(form, "flair_file"),
        seg_bytes,
    )


def _parse_slice_numbers(slice_numbers: Optional[str]) -> Optional[list[int]]:
    if not slice_numbers:
        return None

    try:
        return [int(s.strip()) for s in slice_numbers.split(",")]
    except ValueError:
        raise HTTPException(
            400,
            "Invalid slice_numbers format. Expected comma-separated integers, "
            f"got: {slice_numbers}",
        )


@router.get("/health", tags=["System"])
def health():
    return {"status": "ok", "loaded_models": list(models.keys())}


@router.get("/models/status", tags=["System"])
def model_status():
    return {
        "classification": "loaded" if "classifier" in models else "not_loaded",
        "segmentation": "loaded" if "segmenter" in models else "not_loaded",
        "grading": "loaded" if "grader" in models else "not_loaded",
    }


@router.post(
    "/predict/grade",
    response_model=GradingResult,
    tags=["Inference"],
    openapi_extra=FOUR_MODALITY_REQUEST,
)
async def predict_grade(request: Request):
    """Predict tumor grade from 4-modality MRI.

    `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    if "grader" not in models:
        raise HTTPException(503, "Grading model not loaded - check model path")

    try:
        form = await request.form()
        patient_id = _optional_form_string(form, "patient_id")
        volumes, seg_vol = await _read_four_modality_volumes_from_form(form)
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    return run_grading(volumes, seg_vol, patient_id, tta=1)


@router.post(
    "/predict/classify",
    response_model=ClassificationResult,
    tags=["Inference"],
    openapi_extra=FOUR_MODALITY_REQUEST,
)
async def predict_classify(request: Request):
    """
    Classify tumor type from 4-modality MRI.

    `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    if "classifier" not in models:
        raise HTTPException(503, "Classification model not loaded - check model path")

    try:
        form = await request.form()
        patient_id = _optional_form_string(form, "patient_id")
        volumes, seg_vol = await _read_four_modality_volumes_from_form(form)
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    return run_classification(volumes, seg_vol, patient_id, tta=1)


@router.post("/predict/segment", response_model=SegmentationResult, tags=["Inference"])
async def predict_segment(
    flair_file: UploadFile = File(..., description="FLAIR NIfTI (.nii or .nii.gz)"),
    t1ce_file: UploadFile = File(..., description="T1 contrast-enhanced NIfTI"),
    patient_id: Optional[str] = Form(None),
    slice_numbers: Optional[str] = Form(
        None,
        description="Comma-separated list of slice indices",
    ),
):
    """Segment tumor sub-regions on specified slices."""
    if "segmenter" not in models:
        raise HTTPException(503, "Segmentation model not loaded - check model path")

    try:
        flair_vol = nifti_bytes_to_array(await flair_file.read())
        t1ce_vol = nifti_bytes_to_array(await t1ce_file.read())
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    return run_segmentation(
        flair_vol,
        t1ce_vol,
        patient_id,
        slice_indices=_parse_slice_numbers(slice_numbers),
    )


@router.post(
    "/predict/full",
    response_model=FullDiagnosticResult,
    tags=["Inference"],
    openapi_extra=FULL_DIAGNOSTIC_REQUEST,
)
async def predict_full(request: Request):
    """Run classification + grading + segmentation in a single request.

    `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    t0 = time.time()
    request_id = str(uuid.uuid4())

    try:
        form = await request.form()
        patient_id = _optional_form_string(form, "patient_id")
        slice_numbers = _optional_form_string(form, "slice_numbers")
        t1_file = _required_upload_file(form, "t1_file")
        t1ce_file = _required_upload_file(form, "t1ce_file")
        t2_file = _required_upload_file(form, "t2_file")
        flair_file = _required_upload_file(form, "flair_file")
        t1_bytes = await t1_file.read()
        t1ce_bytes = await t1ce_file.read()
        t2_bytes = await t2_file.read()
        flair_bytes = await flair_file.read()
        seg_bytes = await _read_optional_upload_file(form.get("seg_file"))
    except Exception as e:
        raise HTTPException(400, f"Failed to read uploaded files: {e}")

    try:
        volumes = {
            "brain_t1": nifti_bytes_to_array(t1_bytes),
            "brain_t1ce": nifti_bytes_to_array(t1ce_bytes),
            "brain_t2": nifti_bytes_to_array(t2_bytes),
            "brain_flair": nifti_bytes_to_array(flair_bytes),
        }
        seg_vol = nifti_bytes_to_array(seg_bytes) if seg_bytes else None
        flair_vol = volumes["brain_flair"]
        t1ce_vol = volumes["brain_t1ce"]
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI data: {e}")

    clf_result = run_classification(volumes, seg_vol, patient_id, tta=1)
    grd_result = run_grading(volumes, seg_vol, patient_id, tta=1)
    seg_result = run_segmentation(
        flair_vol,
        t1ce_vol,
        patient_id,
        slice_indices=_parse_slice_numbers(slice_numbers),
    )

    return FullDiagnosticResult(
        request_id=request_id,
        patient_id=patient_id,
        classification=clf_result,
        grading=grd_result,
        segmentation=seg_result,
        processing_time_seconds=round(time.time() - t0, 3),
    )
