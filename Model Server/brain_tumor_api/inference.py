import base64
import os
import tempfile
import time
import uuid
from typing import Optional

import cv2
import nibabel as nib
import numpy as np
from fastapi import HTTPException

from .config import (
    CLF_CLASS_NAMES,
    CLF_IMG_SIZE,
    CLF_NUM_SLICES,
    CLF_TTA_ROUNDS,
    GRD_BATCH_SIZE,
    GRD_CLASS_NAMES,
    GRD_IMG_SIZE,
    GRD_NUM_SLICES,
    GRD_TTA_ROUNDS,
    SEG_IMG_SIZE,
    SEG_VOLUME_SLICES,
    SEG_VOLUME_START,
    SEGMENT_CLASSES,
)
from .model_loader import models
from .schemas import ClassificationResult, GradingResult, SegmentationResult, SlicePrediction


def nifti_bytes_to_array(data: bytes) -> np.ndarray:
    """Write bytes to a temp file, load with nibabel, return fdata."""
    suffix = ".nii.gz" if data[:2] == b"\x1f\x8b" else ".nii"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        tmp_path = f.name
    try:
        arr = nib.load(tmp_path).get_fdata()
    finally:
        os.unlink(tmp_path)
    return arr


def _normalize(img: np.ndarray) -> np.ndarray:
    mn, mx = img.min(), img.max()
    return (img - mn) / (mx - mn) if mx > mn else img


def _build_clf_slices(volumes: dict, seg_volume: Optional[np.ndarray]) -> tuple:
    """
    volumes: dict with keys 'brain_t1', 'brain_t1ce', 'brain_t2', 'brain_flair'
    Returns: (X: np.ndarray[n,240,240,4], slice_indices: list[int])
    """
    modality_order = ["brain_t1", "brain_t1ce", "brain_t2", "brain_flair"]
    depth = int(volumes["brain_t1ce"].shape[2])

    if seg_volume is not None and np.sum(seg_volume > 0) > 0:
        seg_depth = int(seg_volume.shape[2])
        start, end = int(seg_depth * 0.10), int(seg_depth * 0.90)
        if end <= start:
            start, end = 0, seg_depth
        counts = [np.sum(seg_volume[:, :, i] > 0) for i in range(start, end)]
        ranked = sorted(zip(counts, range(start, end)), reverse=True)
        slice_indices = sorted([s for _, s in ranked[:CLF_NUM_SLICES]])
    else:
        start, end = int(depth * 0.10), int(depth * 0.90)
        if end <= start:
            start, end = 0, depth
        slice_indices = np.linspace(start, end, CLF_NUM_SLICES, dtype=int).tolist()

    slices = []
    for idx in slice_indices:
        channels = []
        for mod in modality_order:
            vol = volumes[mod]
            ch = vol[:, :, min(idx, vol.shape[2] - 1)]
            ch = cv2.resize(ch, CLF_IMG_SIZE, interpolation=cv2.INTER_AREA)
            ch = _normalize(ch)
            channels.append(ch)
        slices.append(np.stack(channels, axis=-1).astype("float32"))

    return np.array(slices, dtype="float32"), slice_indices


def _preprocess_clf(X: np.ndarray) -> np.ndarray:
    from tensorflow.keras.applications.resnet50 import preprocess_input as resnet_prep

    rgb = X[:, :, :, :3] * 255.0
    rgb = resnet_prep(rgb)
    flair = X[:, :, :, 3:4]
    return np.concatenate([rgb, flair], axis=-1).astype("float32")


def _augment_clf(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    if np.random.rand() > 0.5:
        img = img[:, ::-1, :]
    angle = np.random.uniform(-20, 20)
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = np.stack(
        [cv2.warpAffine(img[:, :, c], matrix, (w, h)) for c in range(4)],
        axis=-1,
    )
    for c in range(4):
        img[:, :, c] = np.clip(img[:, :, c] * np.random.uniform(0.85, 1.15), 0, 1)
    return img


def _build_grd_slices(
    volumes: dict,
    seg_volume: Optional[np.ndarray],
    num_slices: int,
) -> tuple[np.ndarray, list[int]]:
    """
    volumes: dict with keys 'brain_t1', 'brain_t1ce', 'brain_t2', 'brain_flair'
    Returns: (X: np.ndarray[n,240,240,4], slice_indices: list[int])
    """
    modality_order = ["brain_t1", "brain_t1ce", "brain_t2", "brain_flair"]
    depth = int(volumes["brain_t1ce"].shape[2])

    num_slices = int(num_slices)
    if num_slices < 1:
        raise HTTPException(400, "num_slices must be >= 1")
    num_slices = min(num_slices, max(1, depth))

    if seg_volume is not None and np.sum(seg_volume > 0) > 0:
        seg_depth = int(seg_volume.shape[2])
        start, end = int(seg_depth * 0.10), int(seg_depth * 0.90)
        if end <= start:
            start, end = 0, seg_depth
        counts = [np.sum(seg_volume[:, :, i] > 0) for i in range(start, end)]
        ranked = sorted(zip(counts, range(start, end)), reverse=True)
        slice_indices = sorted([s for _, s in ranked[:num_slices]])
    else:
        start, end = int(depth * 0.10), int(depth * 0.90)
        if end <= start:
            start, end = 0, depth
        slice_indices = np.linspace(start, end, num_slices, dtype=int).tolist()

    slices = []
    for idx in slice_indices:
        channels = []
        for mod in modality_order:
            vol = volumes[mod]
            ch = vol[:, :, min(idx, vol.shape[2] - 1)]
            ch = cv2.resize(ch, GRD_IMG_SIZE, interpolation=cv2.INTER_AREA)
            ch = _normalize(ch)
            channels.append(ch)
        slices.append(np.stack(channels, axis=-1).astype("float32"))

    return np.array(slices, dtype="float32"), slice_indices


def _preprocess_grd(X: np.ndarray) -> np.ndarray:
    from tensorflow.keras.applications.efficientnet_v2 import (
        preprocess_input as effv2_preprocess,
    )

    rgb = X[:, :, :, :3] * 255.0
    rgb = effv2_preprocess(rgb)
    flair = X[:, :, :, 3:4]
    return np.concatenate([rgb, flair], axis=-1).astype("float32")


def _augment_grd(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    if np.random.rand() > 0.5:
        img = img[:, ::-1, :]
    if np.random.rand() > 0.7:
        img = img[::-1, :, :]

    angle = np.random.uniform(-20, 20)
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = np.stack(
        [cv2.warpAffine(img[:, :, c], matrix, (w, h)) for c in range(img.shape[2])],
        axis=-1,
    )

    for c in range(img.shape[2]):
        alpha = np.random.uniform(0.85, 1.15)
        beta = np.random.uniform(-0.05, 0.05)
        img[:, :, c] = np.clip(img[:, :, c] * alpha + beta, 0, 1)
    return img


def run_grading(
    volumes: dict,
    seg_volume: Optional[np.ndarray] = None,
    patient_id: Optional[str] = None,
    tta: int = GRD_TTA_ROUNDS,
) -> GradingResult:
    if "grader" not in models:
        raise HTTPException(503, "Grading model not loaded")

    model = models["grader"]
    t0 = time.time()
    request_id = str(uuid.uuid4())

    if int(tta) < 1:
        raise HTTPException(400, "tta_rounds must be >= 1")

    X_patient, slice_indices = _build_grd_slices(volumes, seg_volume, GRD_NUM_SLICES)
    X = np.array(X_patient, dtype="float32")

    from tensorflow.keras.applications.efficientnet_v2 import (
        preprocess_input as effv2_preprocess,
    )
    from tensorflow.keras.utils import Sequence

    class PlainGenerator(Sequence):
        def __init__(self, X_in: np.ndarray):
            self.X = X_in
            super().__init__()

        def __len__(self):
            return int(np.ceil(len(self.X) / GRD_BATCH_SIZE))

        def __getitem__(self, idx):
            X_batch = self.X[idx * GRD_BATCH_SIZE : (idx + 1) * GRD_BATCH_SIZE].copy()
            rgb = X_batch[:, :, :, :3] * 255.0
            rgb = effv2_preprocess(rgb)
            flair = X_batch[:, :, :, 3:4]
            return np.concatenate([rgb, flair], axis=-1).astype("float32")

    class TTAGenerator(Sequence):
        def __init__(self, X_in: np.ndarray):
            self.X = X_in
            super().__init__()

        def __len__(self):
            return int(np.ceil(len(self.X) / GRD_BATCH_SIZE))

        def __getitem__(self, idx):
            X_batch = self.X[idx * GRD_BATCH_SIZE : (idx + 1) * GRD_BATCH_SIZE].copy()
            for i in range(len(X_batch)):
                X_batch[i] = _augment_grd(X_batch[i])
            rgb = X_batch[:, :, :, :3] * 255.0
            rgb = effv2_preprocess(rgb)
            flair = X_batch[:, :, :, 3:4]
            return np.concatenate([rgb, flair], axis=-1).astype("float32")

    # Baseline prediction is kept for parity/debug; final decision uses TTA.
    _ = model.predict(PlainGenerator(X), verbose=0)

    tta_all = []
    for _ in range(int(tta)):
        probs = model.predict(TTAGenerator(X), verbose=0)
        tta_all.append(probs)

    tta_probs = np.mean(tta_all, axis=0)
    patient_probs = np.mean(tta_probs, axis=0)
    patient_pred = int(np.argmax(patient_probs))
    confidence = float(patient_probs[patient_pred] * 100)

    slice_predictions: list[SlicePrediction] = []
    for i, (z_idx, s_probs) in enumerate(zip(slice_indices, tta_probs)):
        s_pred = int(np.argmax(s_probs))
        slice_predictions.append(
            SlicePrediction(
                slice_number=i + 1,
                z_index=int(z_idx),
                predicted_class=GRD_CLASS_NAMES[s_pred],
                confidence=round(float(s_probs[s_pred] * 100), 2),
                class_probabilities={
                    cls: round(float(s_probs[j] * 100), 2)
                    for j, cls in enumerate(GRD_CLASS_NAMES)
                },
            )
        )

    return GradingResult(
        request_id=request_id,
        patient_id=patient_id,
        predicted_class=GRD_CLASS_NAMES[patient_pred],
        confidence=round(confidence, 2),
        class_probabilities={
            cls: round(float(patient_probs[j] * 100), 2)
            for j, cls in enumerate(GRD_CLASS_NAMES)
        },
        slice_predictions=slice_predictions,
        processing_time_seconds=round(time.time() - t0, 3),
        tta_rounds_used=int(tta),
    )


def run_classification(
    volumes: dict,
    seg_volume: Optional[np.ndarray] = None,
    patient_id: Optional[str] = None,
    tta: int = CLF_TTA_ROUNDS,
) -> ClassificationResult:
    if "classifier" not in models:
        raise HTTPException(503, "Classification model not loaded")

    model = models["classifier"]
    t0 = time.time()
    request_id = str(uuid.uuid4())

    X_patient, slice_indices = _build_clf_slices(volumes, seg_volume)

    tta_rounds = []
    for _ in range(tta):
        X_aug = _preprocess_clf(np.array([_augment_clf(x) for x in X_patient]))
        tta_rounds.append(model.predict(X_aug, batch_size=32, verbose=0))

    tta_probs = np.mean(tta_rounds, axis=0)
    patient_probs = np.mean(tta_probs, axis=0)
    patient_pred = int(np.argmax(patient_probs))
    confidence = float(patient_probs[patient_pred] * 100)

    slice_predictions = []
    for i, (z_idx, s_probs) in enumerate(zip(slice_indices, tta_probs)):
        s_pred = int(np.argmax(s_probs))
        slice_predictions.append(
            SlicePrediction(
                slice_number=i + 1,
                z_index=int(z_idx),
                predicted_class=CLF_CLASS_NAMES[s_pred],
                confidence=round(float(s_probs[s_pred] * 100), 2),
                class_probabilities={
                    cls: round(float(s_probs[j] * 100), 2)
                    for j, cls in enumerate(CLF_CLASS_NAMES)
                },
            )
        )

    return ClassificationResult(
        request_id=request_id,
        patient_id=patient_id,
        predicted_class=CLF_CLASS_NAMES[patient_pred],
        confidence=round(confidence, 2),
        class_probabilities={
            cls: round(float(patient_probs[j] * 100), 2)
            for j, cls in enumerate(CLF_CLASS_NAMES)
        },
        slice_predictions=slice_predictions,
        processing_time_seconds=round(time.time() - t0, 3),
        tta_rounds_used=tta,
    )


def run_segmentation(
    flair_volume: np.ndarray,
    t1ce_volume: np.ndarray,
    patient_id: Optional[str] = None,
    slice_indices: Optional[list[int]] = None,
) -> SegmentationResult:
    if "segmenter" not in models:
        raise HTTPException(503, "Segmentation model not loaded")

    model = models["segmenter"]
    t0 = time.time()
    request_id = str(uuid.uuid4())

    depth = flair_volume.shape[2]

    if slice_indices is None:
        start_slice = min(SEG_VOLUME_START, depth - 1)
        end_slice = min(start_slice + SEG_VOLUME_SLICES, depth)
        slice_indices = list(range(start_slice, end_slice))
    else:
        slice_indices = [s for s in slice_indices if 0 <= s < depth]
        if not slice_indices:
            raise HTTPException(400, f"No valid slice indices provided (volume depth: {depth})")
        slice_indices = sorted(slice_indices)

    full_segmentation = np.zeros(
        (flair_volume.shape[0], flair_volume.shape[1], depth),
        dtype=np.uint8,
    )

    all_masks = []
    region_pixel_counts = {cls_name: 0 for cls_name in SEGMENT_CLASSES.values()}

    for z in slice_indices:
        flair_sl = cv2.resize(flair_volume[:, :, z], (SEG_IMG_SIZE, SEG_IMG_SIZE))
        t1ce_sl = cv2.resize(t1ce_volume[:, :, z], (SEG_IMG_SIZE, SEG_IMG_SIZE))

        for sl in [flair_sl, t1ce_sl]:
            mn, mx = sl.min(), sl.max()
            if mx > mn:
                sl[:] = (sl - mn) / (mx - mn)

        inp = np.stack([flair_sl, t1ce_sl], axis=-1)[np.newaxis]
        pred = model.predict(inp, verbose=0)
        mask = np.argmax(pred[0], axis=-1).astype(np.uint8)

        mask_resized = cv2.resize(
            mask,
            (flair_volume.shape[1], flair_volume.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        )

        full_segmentation[:, :, z] = mask_resized
        all_masks.append(mask)

        for class_idx, class_name in SEGMENT_CLASSES.items():
            region_pixel_counts[class_name] += int(np.sum(mask_resized == class_idx))

    mask_volume = np.stack(all_masks, axis=0)

    mid = mask_volume[len(all_masks) // 2]
    colour_map = np.zeros((*mid.shape, 3), dtype=np.uint8)
    colour_map[mid == 1] = [255, 0, 0]
    colour_map[mid == 2] = [255, 255, 0]
    colour_map[mid == 3] = [0, 255, 0]

    _, buf = cv2.imencode(".png", colour_map)
    mask_b64 = base64.b64encode(buf.tobytes()).decode("utf-8")

    nifti_img = nib.Nifti1Image(full_segmentation, np.eye(4))
    with tempfile.NamedTemporaryFile(suffix=".nii.gz", delete=False) as tmp_file:
        tmp_path = tmp_file.name
    try:
        nib.save(nifti_img, tmp_path)
        with open(tmp_path, "rb") as f:
            nifti_b64 = base64.b64encode(f.read()).decode("utf-8")
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

    total_pixels = full_segmentation.size
    region_stats = {
        cls_name: {
            "pixel_count": region_pixel_counts[cls_name],
            "percentage": round(region_pixel_counts[cls_name] / total_pixels * 100, 2),
        }
        for cls_name in SEGMENT_CLASSES.values()
    }

    return SegmentationResult(
        request_id=request_id,
        patient_id=patient_id,
        mask_png_base64=mask_b64,
        nifti_segmentation_base64=nifti_b64,
        original_shape=tuple(full_segmentation.shape),
        segmented_slices=slice_indices,
        region_stats=region_stats,
        processing_time_seconds=round(time.time() - t0, 3),
        num_slices_segmented=len(all_masks),
    )
