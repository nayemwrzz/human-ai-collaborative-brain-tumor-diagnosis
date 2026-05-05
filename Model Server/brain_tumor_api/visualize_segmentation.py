"""
Visualize and compare T1CE image with actual and predicted segmentations.

This script:
  - Loads T1CE MRI channel from NIfTI file
  - Loads ground truth segmentation
  - Loads predicted segmentation from API output
  - Shows them side-by-side with overlays
"""

from pathlib import Path
from typing import Tuple

import numpy as np
import nibabel as nib
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import cv2

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ⚙️  EDIT THESE SETTINGS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CASE_ID = "BT0005"
DATASET_ROOT = Path(r"D:\thesis_pipeline\UTSW-Glioma")
T1CE_FILE = None  # Auto-detect: set to custom path if needed (e.g., "path/to/brain_t1ce.nii.gz")
GROUND_TRUTH_FILE = None  # Auto-detect: set to custom path if needed
PREDICTED_SEGMENTATION_FILE = "segmentation_result.nii.gz"  # Output from test_segment_with_slices.py
SLICE_TO_SHOW = 80  # Auto-detect middle slice: set to number to show specific slice (e.g., 80)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def find_file(base_dir: Path, candidates: list[str]):
    """Find first existing file from candidates."""
    for name in candidates:
        path = base_dir / name
        if path.exists():
            return path
    return None


def normalize_image(img: np.ndarray) -> np.ndarray:
    """Normalize image to 0-255 range for display."""
    img_min, img_max = img.min(), img.max()
    if img_max > img_min:
        return ((img - img_min) / (img_max - img_min) * 255).astype(np.uint8)
    return img.astype(np.uint8)


def mask_to_rgb(mask: np.ndarray) -> np.ndarray:
    """Convert integer segmentation mask to RGB image."""
    rgb = np.zeros((*mask.shape, 3), dtype=np.uint8)
    # Class 0: Black (NOT tumor)
    rgb[mask == 0] = [0, 0, 0]
    # Class 1: Red (NECROTIC/CORE)
    rgb[mask == 1] = [255, 0, 0]
    # Class 2: Yellow (EDEMA)
    rgb[mask == 2] = [255, 255, 0]
    # Class 3: Green (ENHANCING)
    rgb[mask == 3] = [0, 255, 0]
    return rgb


def overlay_segmentation(image: np.ndarray, mask: np.ndarray, alpha: float = 0.4) -> np.ndarray:
    """
    Overlay segmentation mask on T1CE image.
    
    Args:
        image: Grayscale T1CE image (H, W)
        mask: Segmentation mask (H, W) with values 0-3
        alpha: Transparency of overlay (0-1)
    
    Returns:
        RGB overlay image (H, W, 3)
    """
    # Convert grayscale to RGB
    img_rgb = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    
    # Convert mask to RGB
    mask_rgb = mask_to_rgb(mask)
    
    # Create overlay
    overlay = cv2.addWeighted(img_rgb, 1 - alpha, mask_rgb, alpha, 0)
    return overlay


def compute_iou_per_class(gt_mask: np.ndarray, pred_mask: np.ndarray) -> dict:
    """Compute IoU for each class."""
    class_names = ["NOT tumor", "NECROTIC/CORE", "EDEMA", "ENHANCING"]
    ious = {}
    
    for class_idx in range(4):
        gt = gt_mask == class_idx
        pred = pred_mask == class_idx
        intersection = np.logical_and(gt, pred).sum()
        union = np.logical_or(gt, pred).sum()
        
        if union == 0:
            ious[class_names[class_idx]] = 0.0 if intersection == 0 else 1.0
        else:
            ious[class_names[class_idx]] = float(intersection / union)
    
    return ious


def load_and_visualize():
    """Load files and create visualization."""
    print("=" * 70)
    print("🧠 Segmentation Visualization")
    print("=" * 70)
    
    # Resolve case directory
    case_dir = DATASET_ROOT / CASE_ID
    if not case_dir.exists():
        print(f"❌ Case directory not found: {case_dir}")
        return
    
    print(f"\n📁 Case: {CASE_ID}")
    
    # ─────────────────────────────────────────────────────────────────
    # Load T1CE image
    # ─────────────────────────────────────────────────────────────────
    
    if T1CE_FILE:
        t1ce_path = Path(T1CE_FILE) if T1CE_FILE.startswith("/") or T1CE_FILE[1] == ":" else case_dir / T1CE_FILE
    else:
        t1ce_candidates = ["brain_t1ce.nii.gz", "brain_t1ce.nii", "brain_t1ce_ants.nii.gz"]
        t1ce_path = find_file(case_dir, t1ce_candidates)
    
    if not t1ce_path or not t1ce_path.exists():
        print(f"❌ T1CE file not found")
        return
    
    print(f"   T1CE: {t1ce_path.name}")
    t1ce_volume = nib.load(t1ce_path).get_fdata()
    print(f"   T1CE shape: {t1ce_volume.shape}")
    
    # ─────────────────────────────────────────────────────────────────
    # Load Ground Truth Segmentation
    # ─────────────────────────────────────────────────────────────────
    
    if GROUND_TRUTH_FILE:
        gt_path = Path(GROUND_TRUTH_FILE) if GROUND_TRUTH_FILE.startswith("/") or GROUND_TRUTH_FILE[1] == ":" else case_dir / GROUND_TRUTH_FILE
    else:
        gt_candidates = [
            "tumorseg_FeTS.nii.gz",
            "tumorseg_manual_correction.nii.gz",
            "rtumorseg_manual_correction.nii.gz",
        ]
        gt_path = find_file(case_dir, gt_candidates)
    
    if not gt_path or not gt_path.exists():
        print(f"❌ Ground truth segmentation not found")
        gt_volume = None
    else:
        print(f"   Ground Truth: {gt_path.name}")
        gt_volume = nib.load(gt_path).get_fdata().astype(np.uint8)
        # Map class 4 → 3
        gt_volume[gt_volume == 4] = 3
        print(f"   Ground truth shape: {gt_volume.shape}")
    
    # ─────────────────────────────────────────────────────────────────
    # Load Predicted Segmentation
    # ─────────────────────────────────────────────────────────────────
    
    pred_path = Path(PREDICTED_SEGMENTATION_FILE)
    if not pred_path.exists():
        print(f"❌ Predicted segmentation file not found: {pred_path}")
        return
    
    print(f"   Predicted: {pred_path.name}")
    pred_volume = nib.load(pred_path).get_fdata().astype(np.uint8)
    print(f"   Predicted shape: {pred_volume.shape}")
    
    # ─────────────────────────────────────────────────────────────────
    # Select slice to display
    # ─────────────────────────────────────────────────────────────────
    
    if SLICE_TO_SHOW is not None:
        slice_idx = SLICE_TO_SHOW
    else:
        # Use middle slice of volume
        slice_idx = t1ce_volume.shape[2] // 2
    
    if slice_idx >= t1ce_volume.shape[2]:
        print(f"❌ Slice {slice_idx} out of range (volume has {t1ce_volume.shape[2]} slices)")
        return
    
    print(f"\n📍 Displaying slice: {slice_idx}")
    
    # Extract slices
    t1ce_slice = t1ce_volume[:, :, slice_idx]
    t1ce_slice_norm = normalize_image(t1ce_slice)
    
    if gt_volume is not None:
        gt_slice = gt_volume[:, :, slice_idx]
    else:
        gt_slice = None
    
    pred_slice = pred_volume[:, :, slice_idx]
    
    # ─────────────────────────────────────────────────────────────────
    # Create visualization
    # ─────────────────────────────────────────────────────────────────
    
    fig = plt.figure(figsize=(16, 12))
    fig.suptitle(
        f"Case {CASE_ID} — Segmentation Comparison (Slice {slice_idx})",
        fontsize=16,
        fontweight="bold",
    )
    
    num_rows = 2 if gt_slice is not None else 1
    num_cols = 3
    
    # Row 1: T1CE, Ground Truth, Predicted
    # Row 2: GT Overlay, Pred Overlay, Difference map
    
    # ── T1CE Image ──
    ax = plt.subplot(num_rows, num_cols, 1)
    ax.imshow(t1ce_slice_norm, cmap="gray")
    ax.set_title("T1CE Image", fontsize=12, fontweight="bold")
    ax.axis("off")
    
    if gt_slice is not None:
        # ── Ground Truth Segmentation ──
        ax = plt.subplot(num_rows, num_cols, 2)
        gt_rgb = mask_to_rgb(gt_slice)
        ax.imshow(gt_rgb)
        ax.set_title("Ground Truth Segmentation", fontsize=12, fontweight="bold")
        ax.axis("off")
        
        # ── Predicted Segmentation ──
        ax = plt.subplot(num_rows, num_cols, 3)
        pred_rgb = mask_to_rgb(pred_slice)
        ax.imshow(pred_rgb)
        ax.set_title("Predicted Segmentation", fontsize=12, fontweight="bold")
        ax.axis("off")
        
        # ── Ground Truth Overlay on T1CE ──
        ax = plt.subplot(num_rows, num_cols, 4)
        gt_overlay = overlay_segmentation(t1ce_slice_norm, gt_slice, alpha=0.5)
        ax.imshow(gt_overlay)
        ax.set_title("Ground Truth Overlay", fontsize=12, fontweight="bold")
        ax.axis("off")
        
        # ── Predicted Overlay on T1CE ──
        ax = plt.subplot(num_rows, num_cols, 5)
        pred_overlay = overlay_segmentation(t1ce_slice_norm, pred_slice, alpha=0.5)
        ax.imshow(pred_overlay)
        ax.set_title("Predicted Overlay", fontsize=12, fontweight="bold")
        ax.axis("off")
        
        # ── Difference Map ──
        ax = plt.subplot(num_rows, num_cols, 6)
        difference = (gt_slice != pred_slice).astype(np.uint8) * 255
        diff_with_t1ce = cv2.cvtColor(t1ce_slice_norm, cv2.COLOR_GRAY2RGB)
        diff_with_t1ce[difference > 0] = [200, 200, 200]  # Gray for differences
        ax.imshow(diff_with_t1ce)
        ax.set_title("Prediction Errors (Gray)", fontsize=12, fontweight="bold")
        ax.axis("off")
    else:
        # ── Predicted Segmentation (if no GT) ──
        ax = plt.subplot(num_rows, num_cols, 2)
        pred_rgb = mask_to_rgb(pred_slice)
        ax.imshow(pred_rgb)
        ax.set_title("Predicted Segmentation", fontsize=12, fontweight="bold")
        ax.axis("off")
        
        # ── Predicted Overlay on T1CE ──
        ax = plt.subplot(num_rows, num_cols, 3)
        pred_overlay = overlay_segmentation(t1ce_slice_norm, pred_slice, alpha=0.5)
        ax.imshow(pred_overlay)
        ax.set_title("Predicted Overlay", fontsize=12, fontweight="bold")
        ax.axis("off")
    
    # Add legend
    legend_elements = [
        mpatches.Patch(facecolor=(0 / 255, 0 / 255, 0 / 255), label="NOT tumor (Black)"),
        mpatches.Patch(facecolor=(255 / 255, 0 / 255, 0 / 255), label="NECROTIC/CORE (Red)"),
        mpatches.Patch(facecolor=(255 / 255, 255 / 255, 0 / 255), label="EDEMA (Yellow)"),
        mpatches.Patch(facecolor=(0 / 255, 255 / 255, 0 / 255), label="ENHANCING (Green)"),
    ]
    fig.legend(handles=legend_elements, loc="lower center", ncol=4, fontsize=10)
    
    plt.tight_layout(rect=[0, 0.05, 1, 0.97])
    
    # Save figure
    output_fig = f"segmentation_comparison_slice_{slice_idx}.png"
    plt.savefig(output_fig, dpi=150, bbox_inches="tight")
    print(f"\n💾 Figure saved to: {output_fig}")
    
    # ─────────────────────────────────────────────────────────────────
    # Print metrics
    # ─────────────────────────────────────────────────────────────────
    
    if gt_slice is not None:
        print(f"\n📊 Metrics:")
        ious = compute_iou_per_class(gt_slice, pred_slice)
        for class_name, iou in ious.items():
            print(f"   {class_name:20s} IoU: {iou:.4f}")
        
        macro_iou = np.mean(list(ious.values()))
        print(f"   {'Macro IoU':20s}      {macro_iou:.4f}")
        
        # Pixel-level accuracy
        accuracy = np.mean(gt_slice == pred_slice)
        print(f"   {'Pixel Accuracy':20s}   {accuracy:.4f}")
    
    plt.show()
    print("\n" + "=" * 70)
    print("✅ Visualization complete")
    print("=" * 70)


def main():
    try:
        load_and_visualize()
        return 0
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
