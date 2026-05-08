"""Batch inference client for the Brain Tumor FastAPI server.

Reads all cases from the UTSW metadata TSV, calls POST /predict/full for each
case, writes classification/grading/segmentation results, and saves one
annotated segmentation PNG per successfully processed case.

Examples:
  python brain_tumor_api/infer_all_from_tsv.py
  python brain_tumor_api/infer_all_from_tsv.py --max-cases 5
  python brain_tumor_api/infer_all_from_tsv.py --no-start-server
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import requests


cv2 = None
nib = None
np = None


MODEL_SERVER_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_URL = os.getenv("BRAIN_TUMOR_API_URL", "http://127.0.0.1:8002")
DEFAULT_DATASET_ROOT = Path(
    os.getenv("UTSW_GLIOMA_ROOT", r"D:\UTSW-Glioma\UTSW-Glioma")
)
DEFAULT_METADATA = Path(
    os.getenv("UTSW_GLIOMA_METADATA", str(MODEL_SERVER_ROOT / "UTSW_Glioma_Metadata-2-1.tsv"))
)
DEFAULT_OUTPUT_DIR = MODEL_SERVER_ROOT / "batch_inference_outputs"

MODALITY_CANDIDATES = {
    "t1_file": ["brain_t1.nii.gz", "brain_t1.nii", "brain_t1_ants.nii.gz"],
    "t1ce_file": ["brain_t1ce.nii.gz", "brain_t1ce.nii", "brain_t1ce_ants.nii.gz"],
    "t2_file": ["brain_t2.nii.gz", "brain_t2.nii", "brain_t2_ants.nii.gz"],
    "flair_file": ["brain_flair.nii.gz", "brain_flair.nii", "brain_fl_ants.nii.gz"],
}

SEGMENTATION_CANDIDATES = [
    "rtumorseg_manual_correction.nii.gz",
    "tumorseg_manual_correction.nii.gz",
    "tumorseg_FeTS.nii.gz",
]

GRADE_LABELS = {2: "Grade II", 3: "Grade III", 4: "Grade IV"}
SEGMENT_LABELS = {
    0: "NOT tumor",
    1: "NECROTIC/CORE",
    2: "EDEMA",
    3: "ENHANCING",
}

# Exact OpenCV byte values emitted by the API preview, plus conventional BGR
# values for compatibility if the server-side preview is later corrected.
API_PREVIEW_BGR_TO_LABEL = {
    (0, 0, 0): 0,
    (255, 0, 0): 1,
    (0, 0, 255): 1,
    (255, 255, 0): 2,
    (0, 255, 255): 2,
    (0, 255, 0): 3,
}

DISPLAY_BGR = {
    0: (0, 0, 0),
    1: (0, 0, 255),
    2: (0, 255, 255),
    3: (0, 255, 0),
}


def require_imaging_dependencies() -> None:
    global cv2, nib, np
    if cv2 is not None and nib is not None and np is not None:
        return

    try:
        import cv2 as cv2_module
        import nibabel as nib_module
        import numpy as np_module
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Missing imaging dependency. Activate the same environment used by "
            "the API, or run: pip install -r brain_tumor_api/requirements.txt"
        ) from exc

    cv2 = cv2_module
    nib = nib_module
    np = np_module


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run /predict/full for all cases listed in the metadata TSV."
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="Base URL of the API")
    parser.add_argument("--dataset-root", default=str(DEFAULT_DATASET_ROOT), help="UTSW-Glioma folder")
    parser.add_argument("--metadata", default=str(DEFAULT_METADATA), help="Metadata TSV/CSV path")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory")
    parser.add_argument("--max-cases", type=int, default=0, help="Limit processed cases; 0 means all")
    parser.add_argument("--case-id", action="append", default=[], help="Process only this case ID; repeatable")
    parser.add_argument("--timeout", type=int, default=600, help="HTTP timeout per case in seconds")
    parser.add_argument("--server-timeout", type=int, default=300, help="Seconds to wait for model loading")
    parser.add_argument("--tta-rounds", type=int, default=1, help="Sent for compatibility; API uses 1")
    parser.add_argument(
        "--slice-numbers",
        default="75",
        help="Comma-separated slices for segmentation; default is 75",
    )
    parser.add_argument(
        "--no-start-server",
        action="store_true",
        help="Require an already running API instead of auto-starting uvicorn",
    )
    parser.add_argument(
        "--save-nifti",
        action="store_true",
        help="Also save the predicted segmentation NIfTI returned by the API",
    )
    return parser.parse_args()


def metadata_delimiter(path: Path) -> str:
    return "\t" if path.suffix.lower() == ".tsv" else ","


def load_metadata(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Metadata file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=metadata_delimiter(path))
        return [
            {str(key).strip(): str(value).strip() for key, value in row.items()}
            for row in reader
        ]


def expected_grade(raw_grade: str) -> str:
    raw = str(raw_grade or "").strip()
    if raw == "" or raw.upper() == "NA":
        return ""
    try:
        grade_int = int(round(float(raw)))
    except ValueError:
        return raw
    return GRADE_LABELS.get(grade_int, raw)


def find_first_existing_file(case_dir: Path, candidates: list[str]) -> Optional[Path]:
    for candidate in candidates:
        path = case_dir / candidate
        if path.exists():
            return path
    return None


def resolve_case_files(dataset_root: Path, case_id: str) -> dict[str, Path]:
    case_dir = dataset_root / case_id
    if not case_dir.is_dir():
        raise FileNotFoundError(f"Case folder not found: {case_dir}")

    files: dict[str, Path] = {}
    for field_name, candidates in MODALITY_CANDIDATES.items():
        path = find_first_existing_file(case_dir, candidates)
        if path is None:
            raise FileNotFoundError(f"Missing {field_name} for {case_id} in {case_dir}")
        files[field_name] = path

    seg_path = find_first_existing_file(case_dir, SEGMENTATION_CANDIDATES)
    if seg_path is not None:
        files["seg_file"] = seg_path

    return files


def api_ready(api_url: str, timeout: int) -> tuple[bool, str]:
    try:
        health = requests.get(f"{api_url.rstrip('/')}/health", timeout=timeout)
        health.raise_for_status()

        status = requests.get(f"{api_url.rstrip('/')}/models/status", timeout=timeout)
        status.raise_for_status()
        data = status.json()
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)

    required = {
        "classification": "loaded",
        "grading": "loaded",
        "segmentation": "loaded",
    }
    missing = [
        name for name, expected in required.items() if data.get(name) != expected
    ]
    if missing:
        return False, f"models not loaded: {data}"
    return True, "ready"


def start_server(api_url: str) -> subprocess.Popen:
    if not (api_url.startswith("http://127.0.0.1") or api_url.startswith("http://localhost")):
        raise ValueError("Auto-start is only supported for localhost API URLs")

    env = os.environ.copy()
    env.setdefault("TF_LITE_DISABLE_JAX", "1")
    parsed_url = urlparse(api_url)
    port = str(parsed_url.port or 8002)

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "brain_tumor_api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        port,
    ]
    return subprocess.Popen(
        cmd,
        cwd=str(MODEL_SERVER_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        text=True,
    )


def wait_for_api(api_url: str, timeout_s: int) -> None:
    started_at = time.time()
    last_message = ""
    while time.time() - started_at < timeout_s:
        ready, message = api_ready(api_url, timeout=10)
        if ready:
            return
        last_message = message
        time.sleep(2)
    raise RuntimeError(f"API was not ready within {timeout_s}s: {last_message}")


def encode_file(path: Path) -> tuple[str, object, str]:
    return (path.name, path.open("rb"), "application/octet-stream")


def close_files(files: dict[str, tuple[str, object, str]]) -> None:
    for _, handle, _ in files.values():
        handle.close()


def call_full_api(
    api_url: str,
    case_id: str,
    case_files: dict[str, Path],
    timeout: int,
    tta_rounds: int,
    slice_numbers: Optional[str],
) -> dict:
    endpoint = f"{api_url.rstrip('/')}/predict/full"
    files = {field: encode_file(path) for field, path in case_files.items()}
    data = {"patient_id": case_id, "tta_rounds": str(int(tta_rounds))}
    if slice_numbers:
        data["slice_numbers"] = slice_numbers

    try:
        response = requests.post(endpoint, data=data, files=files, timeout=timeout)
        if not response.ok:
            try:
                body = json.dumps(response.json(), indent=2)
            except Exception:
                body = response.text.strip()
            raise RuntimeError(f"HTTP {response.status_code} from {endpoint}: {body}")
        return response.json()
    finally:
        close_files(files)


def decode_api_mask(mask_png_base64: str) -> np.ndarray:
    image_bytes = base64.b64decode(mask_png_base64)
    buffer = np.frombuffer(image_bytes, dtype=np.uint8)
    image_bgr = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError("Failed to decode API segmentation PNG")

    labels = np.zeros(image_bgr.shape[:2], dtype=np.uint8)
    for color, label in API_PREVIEW_BGR_TO_LABEL.items():
        matches = np.all(image_bgr == np.array(color, dtype=np.uint8), axis=-1)
        labels[matches] = label
    return labels


def load_ground_truth_slice(seg_path: Path, slice_index: int, target_shape: tuple[int, int]) -> np.ndarray:
    volume = nib.load(str(seg_path)).get_fdata()
    z = max(0, min(int(slice_index), volume.shape[2] - 1))
    mask = np.asarray(volume[:, :, z], dtype=np.uint8)
    mask[mask == 4] = 3

    height, width = target_shape
    if mask.shape != (height, width):
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
    return np.asarray(mask, dtype=np.uint8)


def load_mri_slice(image_path: Path, slice_index: int, target_shape: tuple[int, int]) -> np.ndarray:
    volume = nib.load(str(image_path)).get_fdata()
    z = max(0, min(int(slice_index), volume.shape[2] - 1))
    image = np.asarray(volume[:, :, z], dtype=np.float32)

    finite_pixels = image[np.isfinite(image)]
    if finite_pixels.size == 0:
        image_u8 = np.zeros(image.shape, dtype=np.uint8)
    else:
        low, high = np.percentile(finite_pixels, [1, 99])
        if high <= low:
            low = float(np.min(finite_pixels))
            high = float(np.max(finite_pixels))
        if high > low:
            image = np.clip((image - low) / (high - low), 0.0, 1.0)
            image_u8 = np.asarray(image * 255.0, dtype=np.uint8)
        else:
            image_u8 = np.zeros(image.shape, dtype=np.uint8)

    height, width = target_shape
    if image_u8.shape != (height, width):
        image_u8 = cv2.resize(image_u8, (width, height), interpolation=cv2.INTER_LINEAR)
    return cv2.cvtColor(image_u8, cv2.COLOR_GRAY2BGR)


def compute_iou(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[Optional[float], dict[str, Optional[float]]]:
    per_class: dict[str, Optional[float]] = {}
    scores: list[float] = []
    for class_idx, class_name in SEGMENT_LABELS.items():
        true_mask = y_true == class_idx
        pred_mask = y_pred == class_idx
        intersection = int(np.logical_and(true_mask, pred_mask).sum())
        union = int(np.logical_or(true_mask, pred_mask).sum())
        if union == 0:
            per_class[class_name] = None
            continue
        score = float(intersection / union)
        per_class[class_name] = score
        scores.append(score)
    return (float(np.mean(scores)) if scores else None), per_class


def labels_to_bgr(labels: np.ndarray) -> np.ndarray:
    image = np.zeros((*labels.shape, 3), dtype=np.uint8)
    for class_idx, color in DISPLAY_BGR.items():
        image[labels == class_idx] = color
    return image


def overlay_labels(base_bgr: np.ndarray, labels: np.ndarray, alpha: float = 0.48) -> np.ndarray:
    overlay = base_bgr.copy()
    label_colors = labels_to_bgr(labels)
    tumor_mask = labels > 0
    if np.any(tumor_mask):
        blended = cv2.addWeighted(base_bgr, 1.0 - alpha, label_colors, alpha, 0.0)
        overlay[tumor_mask] = blended[tumor_mask]
    return overlay


def overlay_mismatch(base_bgr: np.ndarray, gt_labels: np.ndarray, pred_labels: np.ndarray) -> np.ndarray:
    overlay = overlay_labels(base_bgr, pred_labels)
    mismatch = np.logical_and(gt_labels != pred_labels, np.logical_or(gt_labels > 0, pred_labels > 0))
    overlay[mismatch] = np.asarray((overlay[mismatch] * 0.35) + (190 * 0.65), dtype=np.uint8)
    return overlay


def put_lines(
    canvas: np.ndarray,
    lines: list[str],
    origin: tuple[int, int],
    font_scale: float = 0.52,
    color: tuple[int, int, int] = (30, 30, 30),
) -> None:
    x, y = origin
    for line in lines:
        cv2.putText(
            canvas,
            line,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            color,
            1,
            cv2.LINE_AA,
        )
        y += 22


def draw_panel(canvas: np.ndarray, title: str, image: np.ndarray, x: int, y: int, size: int) -> None:
    cv2.putText(
        canvas,
        title,
        (x, y - 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        (20, 20, 20),
        1,
        cv2.LINE_AA,
    )
    resized = cv2.resize(image, (size, size), interpolation=cv2.INTER_NEAREST)
    canvas[y : y + size, x : x + size] = resized
    cv2.rectangle(canvas, (x, y), (x + size, y + size), (90, 90, 90), 1)


def save_segmentation_png(
    output_path: Path,
    case_id: str,
    expected_tumor: str,
    predicted_tumor: str,
    expected_grade_label: str,
    predicted_grade: str,
    reference_bgr: Optional[np.ndarray],
    pred_labels: np.ndarray,
    gt_labels: Optional[np.ndarray],
    segmentation_score: Optional[float],
    per_class_iou: dict[str, Optional[float]],
    preview_slice: Optional[int],
) -> None:
    panel_size = 220
    margin = 18
    header_h = 154
    legend_h = 36
    has_gt = gt_labels is not None
    panel_count = 3 if has_gt else 2
    width = margin * (panel_count + 1) + panel_size * panel_count
    height = header_h + panel_size + legend_h + margin

    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    score_text = "N/A" if segmentation_score is None else f"{segmentation_score:.4f}"
    put_lines(
        canvas,
        [
            f"Case: {case_id}",
            f"Tumor type: expected={expected_tumor or 'N/A'} predicted={predicted_tumor or 'N/A'}",
            f"Grade: expected={expected_grade_label or 'N/A'} predicted={predicted_grade or 'N/A'}",
            f"Segmentation preview slice: {preview_slice if preview_slice is not None else 'N/A'}",
            f"Segmentation score (macro IoU): {score_text}",
        ],
        (margin, 24),
    )

    cv2.line(canvas, (margin, header_h - 22), (width - margin, header_h - 22), (210, 210, 210), 1)

    top = header_h
    x = margin
    if reference_bgr is None:
        reference_bgr = np.zeros((*pred_labels.shape, 3), dtype=np.uint8)

    if has_gt:
        assert gt_labels is not None
        draw_panel(canvas, "Brain + ground truth", overlay_labels(reference_bgr, gt_labels), x, top, panel_size)
        x += panel_size + margin
    else:
        draw_panel(canvas, "Brain", reference_bgr, x, top, panel_size)
        x += panel_size + margin

    draw_panel(canvas, "Brain + prediction", overlay_labels(reference_bgr, pred_labels), x, top, panel_size)
    x += panel_size + margin
    if has_gt:
        assert gt_labels is not None
        draw_panel(canvas, "Prediction mismatch", overlay_mismatch(reference_bgr, gt_labels, pred_labels), x, top, panel_size)

    legend_y = header_h + panel_size + 25
    legend_x = margin
    for class_idx, class_name in SEGMENT_LABELS.items():
        color = DISPLAY_BGR[class_idx]
        cv2.rectangle(canvas, (legend_x, legend_y - 12), (legend_x + 14, legend_y + 2), color, -1)
        cv2.rectangle(canvas, (legend_x, legend_y - 12), (legend_x + 14, legend_y + 2), (80, 80, 80), 1)
        class_score = per_class_iou.get(class_name)
        suffix = "" if class_score is None else f" {class_score:.2f}"
        cv2.putText(
            canvas,
            f"{class_name}{suffix}",
            (legend_x + 20, legend_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            (30, 30, 30),
            1,
            cv2.LINE_AA,
        )
        legend_x += 158

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), canvas)


def save_nifti_from_payload(output_path: Path, segmentation: dict) -> Optional[str]:
    encoded = segmentation.get("nifti_segmentation_base64")
    if not encoded:
        return None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(base64.b64decode(encoded))
    return str(output_path)


def select_cases(
    metadata_rows: list[dict[str, str]],
    requested_case_ids: set[str],
    max_cases: int,
) -> list[dict[str, str]]:
    selected: list[dict[str, str]] = []
    for row in metadata_rows:
        case_id = row.get("Subject ID", "").strip()
        if not case_id:
            continue
        if requested_case_ids and case_id not in requested_case_ids:
            continue
        selected.append(row)
        if max_cases > 0 and len(selected) >= max_cases:
            break
    return selected


def write_outputs(output_dir: Path, results: list[dict]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "results.json"
    csv_path = output_dir / "results.csv"

    completed = [r for r in results if r.get("status") == "ok"]
    tumor_correct = [r for r in completed if r.get("tumor_type_correct") is not None]
    grade_correct = [r for r in completed if r.get("grade_correct") is not None]
    seg_scores = [
        float(r["segmentation_score"])
        for r in completed
        if r.get("segmentation_score") is not None
    ]
    summary = {
        "cases_total": len(results),
        "cases_ok": len(completed),
        "cases_error": len(results) - len(completed),
        "tumor_type_accuracy": (
            sum(bool(r["tumor_type_correct"]) for r in tumor_correct) / len(tumor_correct)
            if tumor_correct
            else None
        ),
        "grade_accuracy": (
            sum(bool(r["grade_correct"]) for r in grade_correct) / len(grade_correct)
            if grade_correct
            else None
        ),
        "mean_segmentation_score": (sum(seg_scores) / len(seg_scores)) if seg_scores else None,
    }

    json_path.write_text(
        json.dumps({"summary": summary, "results": results}, indent=2),
        encoding="utf-8",
    )

    fieldnames = [
        "case_id",
        "status",
        "expected_tumor_type",
        "predicted_tumor_type",
        "tumor_type_confidence",
        "tumor_type_correct",
        "expected_grade",
        "predicted_grade",
        "grade_confidence",
        "grade_correct",
        "segmentation_score",
        "segmentation_preview_slice",
        "segmentation_png",
        "segmentation_nifti",
        "classification_probabilities",
        "grading_probabilities",
        "segmentation_per_class_iou",
        "region_stats",
        "error",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            row = {name: result.get(name, "") for name in fieldnames}
            for key in [
                "classification_probabilities",
                "grading_probabilities",
                "segmentation_per_class_iou",
                "region_stats",
            ]:
                if isinstance(row[key], (dict, list)):
                    row[key] = json.dumps(row[key], sort_keys=True)
            writer.writerow(row)


def process_case(
    api_url: str,
    dataset_root: Path,
    output_dir: Path,
    row: dict[str, str],
    timeout: int,
    tta_rounds: int,
    slice_numbers: Optional[str],
    save_nifti: bool,
) -> dict:
    require_imaging_dependencies()

    case_id = row.get("Subject ID", "").strip()
    expected_tumor = row.get("Tumor Type", "").strip().upper()
    expected_grade_label = expected_grade(row.get("Tumor Grade", ""))
    case_files = resolve_case_files(dataset_root, case_id)
    payload = call_full_api(
        api_url=api_url,
        case_id=case_id,
        case_files=case_files,
        timeout=timeout,
        tta_rounds=tta_rounds,
        slice_numbers=slice_numbers,
    )

    classification = payload.get("classification", {})
    grading = payload.get("grading", {})
    segmentation = payload.get("segmentation", {})

    predicted_tumor = str(classification.get("predicted_class") or "")
    predicted_grade = str(grading.get("predicted_class") or "")

    pred_labels = decode_api_mask(segmentation["mask_png_base64"])
    segmented_slices = segmentation.get("segmented_slices") or []
    preview_slice = (
        int(segmented_slices[len(segmented_slices) // 2]) if segmented_slices else None
    )

    reference_bgr = None
    if preview_slice is not None:
        reference_bgr = load_mri_slice(
            case_files["t1ce_file"],
            preview_slice,
            target_shape=pred_labels.shape,
        )

    gt_labels = None
    segmentation_score = None
    per_class_iou: dict[str, Optional[float]] = {}
    if "seg_file" in case_files and preview_slice is not None:
        gt_labels = load_ground_truth_slice(
            case_files["seg_file"],
            preview_slice,
            target_shape=pred_labels.shape,
        )
        segmentation_score, per_class_iou = compute_iou(gt_labels, pred_labels)

    seg_png_path = output_dir / "segmentations" / f"{case_id}_segmentation.png"
    save_segmentation_png(
        output_path=seg_png_path,
        case_id=case_id,
        expected_tumor=expected_tumor,
        predicted_tumor=predicted_tumor,
        expected_grade_label=expected_grade_label,
        predicted_grade=predicted_grade,
        reference_bgr=reference_bgr,
        pred_labels=pred_labels,
        gt_labels=gt_labels,
        segmentation_score=segmentation_score,
        per_class_iou=per_class_iou,
        preview_slice=preview_slice,
    )

    nifti_path = None
    if save_nifti:
        nifti_path = save_nifti_from_payload(
            output_dir / "nifti" / f"{case_id}_predicted_segmentation.nii.gz",
            segmentation,
        )

    return {
        "case_id": case_id,
        "status": "ok",
        "expected_tumor_type": expected_tumor,
        "predicted_tumor_type": predicted_tumor,
        "tumor_type_confidence": classification.get("confidence"),
        "tumor_type_correct": predicted_tumor == expected_tumor if expected_tumor else None,
        "expected_grade": expected_grade_label,
        "predicted_grade": predicted_grade,
        "grade_confidence": grading.get("confidence"),
        "grade_correct": (
            predicted_grade == expected_grade_label if expected_grade_label else None
        ),
        "segmentation_score": segmentation_score,
        "segmentation_preview_slice": preview_slice,
        "segmentation_png": str(seg_png_path),
        "segmentation_nifti": nifti_path,
        "classification_probabilities": classification.get("class_probabilities", {}),
        "grading_probabilities": grading.get("class_probabilities", {}),
        "segmentation_per_class_iou": per_class_iou,
        "region_stats": segmentation.get("region_stats", {}),
        "error": "",
    }


def main() -> int:
    args = parse_args()
    api_url = args.api_url.rstrip("/")
    dataset_root = Path(args.dataset_root)
    metadata_path = Path(args.metadata)
    output_dir = Path(args.output_dir)

    if not dataset_root.is_dir():
        raise SystemExit(f"Dataset root not found: {dataset_root}")

    server_proc: Optional[subprocess.Popen] = None
    try:
        ready, message = api_ready(api_url, timeout=10)
        if not ready:
            if args.no_start_server:
                raise RuntimeError(f"API is not ready: {message}")
            print(f"API is not ready ({message}); starting uvicorn ...")
            server_proc = start_server(api_url)
            wait_for_api(api_url, args.server_timeout)
        else:
            print(f"API ready: {api_url}")

        metadata_rows = load_metadata(metadata_path)
        requested_case_ids = {case_id.strip() for case_id in args.case_id if case_id.strip()}
        selected_rows = select_cases(metadata_rows, requested_case_ids, args.max_cases)
        if not selected_rows:
            raise SystemExit("No cases selected from metadata.")

        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[dict] = []
        print(f"Processing {len(selected_rows)} cases")

        for index, row in enumerate(selected_rows, start=1):
            case_id = row.get("Subject ID", "").strip()
            try:
                result = process_case(
                    api_url=api_url,
                    dataset_root=dataset_root,
                    output_dir=output_dir,
                    row=row,
                    timeout=args.timeout,
                    tta_rounds=args.tta_rounds,
                    slice_numbers=args.slice_numbers,
                    save_nifti=args.save_nifti,
                )
                score = result.get("segmentation_score")
                score_text = "N/A" if score is None else f"{float(score):.4f}"
                print(
                    f"[{index}/{len(selected_rows)}] {case_id}: "
                    f"tumor={result['predicted_tumor_type']} "
                    f"grade={result['predicted_grade']} "
                    f"seg_score={score_text}"
                )
            except Exception as exc:  # noqa: BLE001
                result = {
                    "case_id": case_id,
                    "status": "error",
                    "expected_tumor_type": row.get("Tumor Type", "").strip().upper(),
                    "expected_grade": expected_grade(row.get("Tumor Grade", "")),
                    "error": str(exc),
                }
                print(f"[{index}/{len(selected_rows)}] {case_id}: ERROR - {exc}")

            results.append(result)
            write_outputs(output_dir, results)

        print(f"Saved results CSV: {output_dir / 'results.csv'}")
        print(f"Saved results JSON: {output_dir / 'results.json'}")
        print(f"Saved segmentation PNGs: {output_dir / 'segmentations'}")
        return 0
    finally:
        if server_proc is not None:
            try:
                server_proc.terminate()
                server_proc.wait(timeout=20)
            except Exception:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
