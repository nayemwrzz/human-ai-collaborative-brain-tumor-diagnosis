"""Evaluate the brain tumor API against the UTSW Glioma dataset.

This script:
  - reads the metadata TSV to get the expected tumor type
  - finds the MRI files for each case in the dataset folder
  - calls POST /predict/full on the running API
  - reports classification accuracy
  - optionally compares the returned segmentation preview against the
    ground-truth mask slice and reports mean IoU

Usage examples:
  python evaluate_api.py
  python evaluate_api.py --max-cases 10
  python evaluate_api.py --api-url http://127.0.0.1:8002 --json-out results.json
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import os
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import requests
import nibabel as nib


DEFAULT_API_URL = "http://127.0.0.1:8002"
DEFAULT_DATASET_ROOT = Path(r"D:\thesis_pipeline\UTSW-Glioma")
DEFAULT_METADATA_PATH = Path(r"D:\thesis_pipeline\UTSW_Glioma_Metadata-2-1.tsv")

CLASS_NAMES = ["ASTROCYTOMA", "GLIOBLASTOMA", "OLIGOASTROCYTOMA", "OLIGODENDROGLIOMA"]

MODALITY_CANDIDATES = {
    "t1_file": ["brain_t1.nii.gz", "brain_t1.nii", "brain_t1_ants.nii.gz"],
    "t1ce_file": ["brain_t1ce.nii.gz", "brain_t1ce_ants.nii.gz"],
    "t2_file": ["brain_t2.nii.gz", "brain_t2_ants.nii.gz"],
    "flair_file": ["brain_flair.nii.gz", "brain_fl_ants.nii.gz"],
}

SEGMENTATION_CANDIDATES = [
    "tumorseg_FeTS.nii.gz",
    "tumorseg_manual_correction.nii.gz",
    "rtumorseg_manual_correction.nii.gz",
]

SEGMENTATION_COLORS = {
    (0, 0, 0): 0,
    (255, 0, 0): 1,
    (255, 255, 0): 2,
    (0, 255, 0): 3,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the brain tumor API on the UTSW Glioma dataset.")
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="Base URL of the running API")
    parser.add_argument("--dataset-root", default=str(DEFAULT_DATASET_ROOT), help="Path to the UTSW-Glioma folder")
    parser.add_argument("--metadata", default=str(DEFAULT_METADATA_PATH), help="Path to the metadata TSV file")
    parser.add_argument("--max-cases", type=int, default=0, help="Limit the number of cases to evaluate (0 = all)")
    parser.add_argument("--tta-rounds", type=int, default=None, help="Override classification TTA rounds")
    parser.add_argument("--timeout", type=int, default=180, help="HTTP timeout per request in seconds")
    parser.add_argument("--skip-segmentation", action="store_true", help="Only evaluate classification")
    parser.add_argument("--json-out", default=None, help="Optional path to save the raw per-case results as JSON")
    return parser.parse_args()


def find_first_existing_file(case_dir: Path, candidates: list[str]) -> Optional[Path]:
    for candidate in candidates:
        path = case_dir / candidate
        if path.exists():
            return path
    return None


def load_metadata(metadata_path: Path) -> list[dict[str, str]]:
    with metadata_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return [
            {str(key).strip(): str(value).strip() for key, value in row.items()}
            for row in reader
        ]


def resolve_case_paths(dataset_root: Path, case_id: str) -> Optional[dict[str, Path]]:
    case_dir = dataset_root / case_id
    if not case_dir.exists():
        return None

    resolved: dict[str, Path] = {}
    for field_name, candidates in MODALITY_CANDIDATES.items():
        path = find_first_existing_file(case_dir, candidates)
        if path is None:
            return None
        resolved[field_name] = path

    seg_path = find_first_existing_file(case_dir, SEGMENTATION_CANDIDATES)
    if seg_path is not None:
        resolved["seg_file"] = seg_path

    return resolved


def encode_file(path: Path) -> tuple[str, object, str]:
    return (path.name, open(path, "rb"), "application/octet-stream")


def close_file_handles(files: dict[str, tuple[str, object, str]]) -> None:
    for _, (_, handle, _) in files.items():
        handle.close()


def api_health_check(api_url: str, timeout: int) -> None:
    response = requests.get(f"{api_url.rstrip('/')}/health", timeout=timeout)
    response.raise_for_status()


def decode_segmentation_preview(mask_png_base64: str) -> np.ndarray:
    image_bytes = base64.b64decode(mask_png_base64)
    buffer = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Failed to decode segmentation PNG preview")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def rgb_preview_to_labels(rgb_mask: np.ndarray) -> np.ndarray:
    labels = np.zeros(rgb_mask.shape[:2], dtype=np.uint8)
    for color, label in SEGMENTATION_COLORS.items():
        matches = np.all(rgb_mask == np.array(color, dtype=np.uint8), axis=-1)
        labels[matches] = label
    return labels


def load_ground_truth_slice(seg_path: Path) -> tuple[np.ndarray, int]:
    volume = nib.load(str(seg_path)).get_fdata()
    depth = volume.shape[2]
    start_slice = min(60, depth - 1)
    end_slice = min(start_slice + 32, depth)
    mid_slice = start_slice + ((end_slice - start_slice) // 2)
    return volume[:, :, mid_slice], mid_slice


def resize_mask(mask: np.ndarray, target_size: int = 128) -> np.ndarray:
    if mask.shape == (target_size, target_size):
        return mask
    from cv2 import INTER_NEAREST, resize

    return resize(mask, (target_size, target_size), interpolation=INTER_NEAREST)


def compute_macro_iou(y_true: np.ndarray, y_pred: np.ndarray, num_classes: int = 4) -> float:
    scores: list[float] = []
    for class_idx in range(num_classes):
        true_mask = y_true == class_idx
        pred_mask = y_pred == class_idx
        intersection = np.logical_and(true_mask, pred_mask).sum()
        union = np.logical_or(true_mask, pred_mask).sum()
        if union == 0:
            continue
        scores.append(float(intersection / union))
    return float(np.mean(scores)) if scores else 0.0


def run_case(
    api_url: str,
    case_id: str,
    case_paths: dict[str, Path],
    expected_label: str,
    timeout: int,
    tta_rounds: Optional[int],
    skip_segmentation: bool,
) -> dict:
    endpoint = f"{api_url.rstrip('/')}/predict/full"

    files: dict[str, tuple[str, object, str]] = {
        field_name: encode_file(path)
        for field_name, path in case_paths.items()
        if field_name != "seg_file"
    }

    if "seg_file" in case_paths:
        files["seg_file"] = encode_file(case_paths["seg_file"])

    data = {"patient_id": case_id}
    if tta_rounds is not None:
        data["tta_rounds"] = str(tta_rounds)

    try:
        response = requests.post(endpoint, files=files, data=data, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    finally:
        close_file_handles(files)

    classification = payload.get("classification", {})
    segmentation = payload.get("segmentation", {}) if not skip_segmentation else {}

    predicted_label = classification.get("predicted_class")
    classification_correct = bool(predicted_label == expected_label)

    result = {
        "case_id": case_id,
        "expected_label": expected_label,
        "predicted_label": predicted_label,
        "classification_correct": classification_correct,
        "classification_confidence": classification.get("confidence"),
        "classification_probabilities": classification.get("class_probabilities", {}),
        "segmentation_iou": None,
        "segmentation_available": False,
    }

    if not skip_segmentation and "seg_file" in case_paths and segmentation.get("mask_png_base64"):
        rgb_preview = decode_segmentation_preview(segmentation["mask_png_base64"])
        pred_labels = rgb_preview_to_labels(rgb_preview)

        gt_slice, gt_slice_index = load_ground_truth_slice(case_paths["seg_file"])
        gt_slice = resize_mask(gt_slice, target_size=pred_labels.shape[0])
        gt_slice = np.asarray(gt_slice, dtype=np.uint8)
        gt_slice[gt_slice == 4] = 3

        result.update(
            {
                "segmentation_available": True,
                "segmentation_slice_index": gt_slice_index,
                "segmentation_iou": compute_macro_iou(gt_slice, pred_labels),
                "region_stats": segmentation.get("region_stats", {}),
            }
        )

    return result


def main() -> int:
    args = parse_args()
    api_url = args.api_url.rstrip("/")
    dataset_root = Path(args.dataset_root)
    metadata_path = Path(args.metadata)

    api_health_check(api_url, args.timeout)

    metadata_rows = load_metadata(metadata_path)
    if not metadata_rows:
        raise SystemExit("Metadata TSV appears to be empty or unreadable.")

    header_keys = set(metadata_rows[0].keys())
    if "Subject ID" not in header_keys or "Tumor Type" not in header_keys:
        raise SystemExit("Metadata TSV must contain 'Subject ID' and 'Tumor Type' columns.")

    rows: list[dict] = []
    for record in metadata_rows:
        case_id = str(record.get("Subject ID", "")).strip()
        expected_label = str(record.get("Tumor Type", "")).strip().upper()
        if expected_label not in CLASS_NAMES:
            continue

        case_paths = resolve_case_paths(dataset_root, case_id)
        if case_paths is None:
            continue

        rows.append(
            {
                "case_id": case_id,
                "expected_label": expected_label,
                "case_paths": case_paths,
            }
        )

    if args.max_cases and args.max_cases > 0:
        rows = rows[: args.max_cases]

    if not rows:
        raise SystemExit("No valid cases found. Check the dataset path and metadata file.")

    results: list[dict] = []
    classification_correct = 0
    evaluated_segmentation = 0
    segmentation_ious: list[float] = []

    print(f"Evaluating {len(rows)} cases against {api_url}")

    for index, row in enumerate(rows, start=1):
        case_id = row["case_id"]
        expected_label = row["expected_label"]
        case_paths = row["case_paths"]

        try:
            result = run_case(
                api_url=api_url,
                case_id=case_id,
                case_paths=case_paths,
                expected_label=expected_label,
                timeout=args.timeout,
                tta_rounds=args.tta_rounds,
                skip_segmentation=args.skip_segmentation,
            )
            results.append(result)

            classification_correct += int(result["classification_correct"])
            if result.get("segmentation_iou") is not None:
                evaluated_segmentation += 1
                segmentation_ious.append(float(result["segmentation_iou"]))

            print(
                f"[{index:03d}/{len(rows):03d}] {case_id}: "
                f"expected={expected_label} predicted={result['predicted_label']} "
                f"correct={result['classification_correct']}"
            )
            if result.get("segmentation_iou") is not None:
                print(f"           segmentation IoU={result['segmentation_iou']:.4f}")

        except Exception as exc:
            results.append(
                {
                    "case_id": case_id,
                    "expected_label": expected_label,
                    "error": str(exc),
                }
            )
            print(f"[{index:03d}/{len(rows):03d}] {case_id}: ERROR - {exc}")

    evaluated_cases = len([row for row in results if "predicted_label" in row])
    accuracy = classification_correct / evaluated_cases if evaluated_cases else 0.0
    mean_iou = float(np.mean(segmentation_ious)) if segmentation_ious else 0.0

    print()
    print("Summary")
    print(f"  Cases evaluated: {evaluated_cases}")
    print(f"  Classification accuracy: {accuracy:.4f}")
    if args.skip_segmentation:
        print("  Segmentation evaluation: skipped")
    else:
        print(f"  Segmentation cases evaluated: {evaluated_segmentation}")
        print(f"  Mean segmentation IoU: {mean_iou:.4f}")

    if args.json_out:
        output_path = Path(args.json_out)
        output_path.write_text(json.dumps({"summary": {
            "cases_evaluated": evaluated_cases,
            "classification_accuracy": accuracy,
            "segmentation_cases_evaluated": evaluated_segmentation,
            "mean_segmentation_iou": mean_iou,
        }, "results": results}, indent=2), encoding="utf-8")
        print(f"Saved detailed results to {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
