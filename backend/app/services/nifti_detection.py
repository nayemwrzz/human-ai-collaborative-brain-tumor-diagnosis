from dataclasses import dataclass
from pathlib import PurePosixPath
import re

SAFE_SEGMENTATION_PRIORITY = [
    "tumorseg_manual_correction.nii.gz",
    "rtumorseg_manual_correction.nii.gz",
    "tumorseg_fets.nii.gz",
]


@dataclass(frozen=True)
class DetectedNiftiFile:
    filename: str
    modality: str
    file_role: str
    is_registered: bool
    is_ground_truth_candidate: bool
    segmentation_source_type: str | None = None


def is_allowed_nifti_filename(filename: str) -> bool:
    lowered = filename.lower()
    return lowered.endswith(".nii") or lowered.endswith(".nii.gz")


def sanitize_path_part(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} is required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", cleaned):
        raise ValueError(f"{field_name} contains unsafe characters")
    if cleaned in {".", ".."} or ".." in cleaned:
        raise ValueError(f"{field_name} cannot contain path traversal")
    return cleaned


def sanitize_filename(filename: str | None) -> str:
    if not filename:
        raise ValueError("filename is required")
    name = PurePosixPath(filename.replace("\\", "/")).name.strip()
    if name != filename.strip():
        raise ValueError("filename must not include directories")
    if not is_allowed_nifti_filename(name):
        raise ValueError("Only .nii and .nii.gz files are allowed")
    return sanitize_path_part(name, "filename")


def detect_nifti_file_type(filename: str) -> DetectedNiftiFile:
    safe_name = sanitize_filename(filename)
    lowered = safe_name.lower()
    mapping: dict[str, tuple[str, str, bool, bool]] = {
        "brain_flair.nii.gz": ("FLAIR", "INPUT", False, False),
        "brain_fl_ants.nii.gz": ("FLAIR", "INPUT", True, False),
        "brain_t1.nii.gz": ("T1", "INPUT", False, False),
        "brain_t1_ants.nii.gz": ("T1", "INPUT", True, False),
        "brain_t1ce.nii.gz": ("T1CE", "INPUT", False, False),
        "brain_t1ce_ants.nii.gz": ("T1CE", "INPUT", True, False),
        "brain_t2.nii.gz": ("T2", "INPUT", False, False),
        "brain_t2_ants.nii.gz": ("T2", "INPUT", True, False),
        "rtumorseg_manual_correction.nii.gz": ("SEG_GT", "GROUND_TRUTH", False, True),
        "tumorseg_fets.nii.gz": ("SEG_GT", "GROUND_TRUTH", False, True),
        "tumorseg_manual_correction.nii.gz": ("SEG_GT", "GROUND_TRUTH", False, True),
    }
    modality, file_role, is_registered, is_gt = mapping.get(lowered, ("OTHER", "UNKNOWN", False, False))
    return DetectedNiftiFile(
        filename=safe_name,
        modality=modality,
        file_role=file_role,
        is_registered=is_registered,
        is_ground_truth_candidate=is_gt,
        segmentation_source_type="IMPORTED_GT" if is_gt else None,
    )


def choose_default_ground_truth(filenames: list[str]) -> str | None:
    lowered_to_original = {filename.lower(): filename for filename in filenames}
    for candidate in SAFE_SEGMENTATION_PRIORITY:
        if candidate in lowered_to_original:
            return lowered_to_original[candidate]
    return None
