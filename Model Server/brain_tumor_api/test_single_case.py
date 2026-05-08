"""
Test a single case with detailed segmentation visualization.

Evaluates one patient case and displays:
  - Classification result with confidence
  - Ground truth segmentation mask (actual)
  - Predicted segmentation mask (from API)
  - Side-by-side comparison
  - Per-region statistics
  - IoU metrics

Usage:
  python test_single_case.py --case-id BT0001
  python test_single_case.py --case-id BT0002 --api-url http://127.0.0.1:8002
"""

import argparse
import base64
import csv
import os
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import requests
import nibabel as nib
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Configuration
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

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

# Color mapping for segmentation classes
SEGMENTATION_COLORS = {
    (0, 0, 0): 0,        # Black → NOT tumor
    (255, 0, 0): 1,      # Red → NECROTIC/CORE
    (255, 255, 0): 2,    # Yellow → EDEMA
    (0, 255, 0): 3,      # Green → ENHANCING
}

CLASS_LABELS = {
    0: "NOT tumor",
    1: "NECROTIC/CORE",
    2: "EDEMA",
    3: "ENHANCING",
}

CLASS_COLORS_RGB = {
    0: (0, 0, 0),        # Black
    1: (255, 0, 0),      # Red
    2: (255, 255, 0),    # Yellow
    3: (0, 255, 0),      # Green
}


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Helper Functions
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def parse_args():
    parser = argparse.ArgumentParser(
        description="Evaluate a single brain tumor case with detailed segmentation visualization."
    )
    parser.add_argument(
        "--case-id",
        type=str,
        default=None,
        help="Case ID to evaluate (e.g., BT0001). If not provided, uses first valid case.",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default=DEFAULT_API_URL,
        help="Base URL of the running API",
    )
    parser.add_argument(
        "--dataset-root",
        type=str,
        default=str(DEFAULT_DATASET_ROOT),
        help="Path to UTSW-Glioma dataset",
    )
    parser.add_argument(
        "--metadata",
        type=str,
        default=str(DEFAULT_METADATA_PATH),
        help="Path to metadata TSV",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="HTTP timeout in seconds",
    )
    parser.add_argument(
        "--tta-rounds",
        type=int,
        default=None,
        help="Override TTA rounds for classification",
    )
    return parser.parse_args()


def find_first_existing_file(case_dir: Path, candidates: list[str]) -> Optional[Path]:
    """Find first existing file from a list of candidates."""
    for candidate in candidates:
        path = case_dir / candidate
        if path.exists():
            return path
    return None


def load_metadata(metadata_path: Path) -> list[dict]:
    """Load metadata from TSV file."""
    with metadata_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return [
            {str(key).strip(): str(value).strip() for key, value in row.items()}
            for row in reader
        ]


def resolve_case_paths(dataset_root: Path, case_id: str) -> Optional[dict]:
    """Resolve all required file paths for a case."""
    case_dir = dataset_root / case_id
    if not case_dir.exists():
        return None

    resolved = {}
    for field_name, candidates in MODALITY_CANDIDATES.items():
        path = find_first_existing_file(case_dir, candidates)
        if path is None:
            return None
        resolved[field_name] = path

    seg_path = find_first_existing_file(case_dir, SEGMENTATION_CANDIDATES)
    if seg_path is not None:
        resolved["seg_file"] = seg_path

    return resolved


def encode_file(path: Path) -> tuple:
    """Encode file for multipart form submission."""
    return (path.name, open(path, "rb"), "application/octet-stream")


def close_file_handles(files: dict):
    """Close all opened file handles."""
    for _, (_, handle, _) in files.items():
        handle.close()


def decode_segmentation_preview(mask_png_base64: str) -> np.ndarray:
    """Decode base64 PNG mask back to RGB numpy array."""
    image_bytes = base64.b64decode(mask_png_base64)
    buffer = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Failed to decode segmentation PNG preview")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def rgb_preview_to_labels(rgb_mask: np.ndarray) -> np.ndarray:
    """Convert RGB color-coded mask to integer class labels."""
    labels = np.zeros(rgb_mask.shape[:2], dtype=np.uint8)
    for color, label in SEGMENTATION_COLORS.items():
        matches = np.all(rgb_mask == np.array(color, dtype=np.uint8), axis=-1)
        labels[matches] = label
    return labels


def load_ground_truth_slice(seg_path: Path) -> tuple:
    """Load ground truth segmentation mask (middle slice)."""
    volume = nib.load(str(seg_path)).get_fdata()
    depth = volume.shape[2]
    start_slice = min(60, depth - 1)
    end_slice = min(start_slice + 32, depth)
    mid_slice = start_slice + ((end_slice - start_slice) // 2)
    return volume[:, :, mid_slice], mid_slice


def resize_mask(mask: np.ndarray, target_size: int = 128) -> np.ndarray:
    """Resize segmentation mask to target size using nearest neighbor."""
    if mask.shape == (target_size, target_size):
        return mask
    return cv2.resize(mask, (target_size, target_size), interpolation=cv2.INTER_NEAREST)


def compute_iou_per_class(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Compute IoU for each class."""
    ious = {}
    for class_idx in range(4):
        true_mask = y_true == class_idx
        pred_mask = y_pred == class_idx
        intersection = np.logical_and(true_mask, pred_mask).sum()
        union = np.logical_or(true_mask, pred_mask).sum()
        if union == 0:
            ious[CLASS_LABELS[class_idx]] = 0.0 if intersection == 0 else 1.0
        else:
            ious[CLASS_LABELS[class_idx]] = float(intersection / union)
    return ious


def compute_macro_iou(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Compute macro-averaged IoU across all classes."""
    ious = compute_iou_per_class(y_true, y_pred)
    return float(np.mean(list(ious.values())))


def mask_to_rgb(mask: np.ndarray) -> np.ndarray:
    """Convert integer mask to RGB image for visualization."""
    rgb = np.zeros((*mask.shape, 3), dtype=np.uint8)
    for class_idx, color in CLASS_COLORS_RGB.items():
        rgb[mask == class_idx] = color
    return rgb


def api_health_check(api_url: str, timeout: int):
    """Check if API is running."""
    try:
        response = requests.get(f"{api_url.rstrip('/')}/health", timeout=timeout)
        response.raise_for_status()
        return True
    except Exception as e:
        print(f"❌ API health check failed: {e}")
        return False


def run_case(
    api_url: str,
    case_id: str,
    case_paths: dict,
    expected_label: str,
    timeout: int,
    tta_rounds: Optional[int],
) -> dict:
    """Call API for classification and segmentation."""
    endpoint = f"{api_url.rstrip('/')}/predict/full"

    files = {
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
    segmentation = payload.get("segmentation", {})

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
        "segmentation_iou_per_class": None,
        "segmentation_available": False,
        "predicted_mask": None,
        "ground_truth_mask": None,
        "region_stats": None,
    }

    if "seg_file" in case_paths and segmentation.get("mask_png_base64"):
        # Decode predicted segmentation
        rgb_preview = decode_segmentation_preview(segmentation["mask_png_base64"])
        pred_labels = rgb_preview_to_labels(rgb_preview)

        # Load ground truth
        gt_slice, gt_slice_index = load_ground_truth_slice(case_paths["seg_file"])
        gt_slice = resize_mask(gt_slice, target_size=pred_labels.shape[0])
        gt_slice = np.asarray(gt_slice, dtype=np.uint8)
        gt_slice[gt_slice == 4] = 3  # Map class 4 → 3

        # Compute metrics
        iou_per_class = compute_iou_per_class(gt_slice, pred_labels)
        macro_iou = compute_macro_iou(gt_slice, pred_labels)

        result.update(
            {
                "segmentation_available": True,
                "segmentation_slice_index": gt_slice_index,
                "segmentation_iou": macro_iou,
                "segmentation_iou_per_class": iou_per_class,
                "region_stats": segmentation.get("region_stats", {}),
                "predicted_mask": pred_labels,
                "ground_truth_mask": gt_slice,
            }
        )

    return result


def visualize_segmentation(result: dict):
    """Create detailed visualization of ground truth vs predicted segmentation."""
    if not result["segmentation_available"]:
        print("⚠️  No segmentation data available")
        return

    gt_mask = result["ground_truth_mask"]
    pred_mask = result["predicted_mask"]

    # Convert masks to RGB for visualization
    gt_rgb = mask_to_rgb(gt_mask)
    pred_rgb = mask_to_rgb(pred_mask)

    # Create figure with subplots
    fig, axes = plt.subplots(2, 2, figsize=(14, 12))
    fig.suptitle(
        f"Case {result['case_id']} — Segmentation Comparison\n"
        f"Ground Truth vs Predicted (Macro IoU: {result['segmentation_iou']:.4f})",
        fontsize=14,
        fontweight="bold",
    )

    # ── Ground Truth ──
    ax = axes[0, 0]
    ax.imshow(gt_rgb, cmap="gray")
    ax.set_title("Ground Truth Segmentation", fontsize=12, fontweight="bold")
    ax.axis("off")

    # ── Predicted ──
    ax = axes[0, 1]
    ax.imshow(pred_rgb, cmap="gray")
    ax.set_title("Predicted Segmentation", fontsize=12, fontweight="bold")
    ax.axis("off")

    # ── Overlay (GT as background, mismatches highlighted) ──
    ax = axes[1, 0]
    overlay = gt_rgb.copy()
    mismatch = gt_mask != pred_mask
    overlay[mismatch] = [200, 200, 200]  # Gray for mismatches
    ax.imshow(overlay)
    ax.set_title("Prediction Errors (Gray = Mismatch)", fontsize=12, fontweight="bold")
    ax.axis("off")

    # ── IoU Metrics ──
    ax = axes[1, 1]
    ax.axis("off")

    # Classification info
    class_text = f"""
═══════════════════════════════════
CLASSIFICATION
═══════════════════════════════════
Expected: {result['expected_label']}
Predicted: {result['predicted_label']}
Correct: {'✅ YES' if result['classification_correct'] else '❌ NO'}
Confidence: {result['classification_confidence']:.2f}%

Probabilities:
"""
    for cls, prob in result["classification_probabilities"].items():
        class_text += f"  {cls:20s} {prob:6.2f}%\n"

    # Segmentation IoU metrics
    iou_text = f"""

═══════════════════════════════════
SEGMENTATION (IoU)
═══════════════════════════════════
Macro IoU: {result['segmentation_iou']:.4f}

Per-Class IoU:
"""
    for cls_name, iou in result["segmentation_iou_per_class"].items():
        iou_text += f"  {cls_name:20s} {iou:.4f}\n"

    # Region statistics
    region_text = f"""

═══════════════════════════════════
REGION STATISTICS
═══════════════════════════════════
"""
    for region_name, stats in result["region_stats"].items():
        pixels = stats.get("pixel_count", 0)
        pct = stats.get("percentage", 0.0)
        region_text += f"  {region_name:20s} {pixels:8d} pixels ({pct:6.2f}%)\n"

    full_text = class_text + iou_text + region_text
    ax.text(
        0.05,
        0.95,
        full_text,
        transform=ax.transAxes,
        fontfamily="monospace",
        fontsize=9,
        verticalalignment="top",
        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.3),
    )

    # Legend for colors
    legend_elements = [
        mpatches.Patch(facecolor=(0 / 255, 0 / 255, 0 / 255), label="NOT tumor (Black)"),
        mpatches.Patch(facecolor=(255 / 255, 0 / 255, 0 / 255), label="NECROTIC/CORE (Red)"),
        mpatches.Patch(facecolor=(255 / 255, 255 / 255, 0 / 255), label="EDEMA (Yellow)"),
        mpatches.Patch(facecolor=(0 / 255, 255 / 255, 0 / 255), label="ENHANCING (Green)"),
    ]
    fig.legend(handles=legend_elements, loc="lower center", ncol=4, fontsize=10)

    plt.tight_layout(rect=[0, 0.05, 1, 0.98])
    plt.savefig("segmentation_comparison.png", dpi=150, bbox_inches="tight")
    print("\n✅ Visualization saved to: segmentation_comparison.png")
    plt.show()


def print_summary(result: dict):
    """Print detailed summary of evaluation results."""
    print("\n" + "=" * 70)
    print(f"EVALUATION RESULTS FOR CASE: {result['case_id']}")
    print("=" * 70)

    # Classification results
    print(f"\n📊 CLASSIFICATION")
    print(f"  Expected tumor type: {result['expected_label']}")
    print(f"  Predicted tumor type: {result['predicted_label']}")
    print(f"  Classification: {'✅ CORRECT' if result['classification_correct'] else '❌ INCORRECT'}")
    print(f"  Confidence: {result['classification_confidence']:.2f}%")

    print(f"\n  Class Probabilities:")
    for cls, prob in sorted(
        result["classification_probabilities"].items(),
        key=lambda x: x[1],
        reverse=True,
    ):
        marker = "→" if cls == result["predicted_label"] else " "
        print(f"    {marker} {cls:25s} {prob:6.2f}%")

    # Segmentation results
    if result["segmentation_available"]:
        print(f"\n🎯 SEGMENTATION")
        print(f"  Macro IoU: {result['segmentation_iou']:.4f}")
        print(f"  Ground truth slice index: {result['segmentation_slice_index']}")

        print(f"\n  Per-Class IoU:")
        for cls_name, iou in result["segmentation_iou_per_class"].items():
            print(f"    • {cls_name:20s} {iou:.4f}")

        print(f"\n  Region Statistics (Predicted):")
        for region_name, stats in result["region_stats"].items():
            pixels = stats.get("pixel_count", 0)
            pct = stats.get("percentage", 0.0)
            print(f"    • {region_name:20s} {pixels:8d} pixels ({pct:6.2f}%)")
    else:
        print(f"\n⚠️  No segmentation data available for this case")

    print("\n" + "=" * 70)


def main():
    args = parse_args()

    print("🧠 Brain Tumor API — Single Case Evaluation")
    print("=" * 70)

    # Check API health
    if not api_health_check(args.api_url, args.timeout):
        return 1

    # Load dataset paths
    dataset_root = Path(args.dataset_root)
    metadata_path = Path(args.metadata)

    if not dataset_root.exists():
        print(f"❌ Dataset root not found: {dataset_root}")
        return 1

    if not metadata_path.exists():
        print(f"❌ Metadata file not found: {metadata_path}")
        return 1

    # Load metadata and find case
    metadata_rows = load_metadata(metadata_path)
    valid_cases = []

    for record in metadata_rows:
        case_id = str(record.get("Subject ID", "")).strip()
        expected_label = str(record.get("Tumor Type", "")).strip().upper()

        if expected_label not in CLASS_NAMES:
            continue

        case_paths = resolve_case_paths(dataset_root, case_id)
        if case_paths is None:
            continue

        valid_cases.append(
            {
                "case_id": case_id,
                "expected_label": expected_label,
                "case_paths": case_paths,
            }
        )

    if not valid_cases:
        print("❌ No valid cases found")
        return 1

    # Select case
    if args.case_id:
        target_case = next((c for c in valid_cases if c["case_id"] == args.case_id), None)
        if target_case is None:
            print(f"❌ Case {args.case_id} not found")
            print(f"   Available cases: {[c['case_id'] for c in valid_cases[:10]]}")
            return 1
    else:
        target_case = valid_cases[0]
        print(f"ℹ️  No case specified, using first valid case: {target_case['case_id']}")

    # Run evaluation
    print(f"\n📁 Evaluating case: {target_case['case_id']}")
    print(f"🔗 API URL: {args.api_url}")

    try:
        result = run_case(
            api_url=args.api_url,
            case_id=target_case["case_id"],
            case_paths=target_case["case_paths"],
            expected_label=target_case["expected_label"],
            timeout=args.timeout,
            tta_rounds=args.tta_rounds,
        )
    except Exception as e:
        print(f"❌ Error during evaluation: {e}")
        import traceback

        traceback.print_exc()
        return 1

    # Print results
    print_summary(result)

    # Visualize segmentation
    if result["segmentation_available"]:
        visualize_segmentation(result)

    return 0


if __name__ == "__main__":
    exit(main())
