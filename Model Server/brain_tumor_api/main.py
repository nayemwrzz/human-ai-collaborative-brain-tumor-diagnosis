"""
Brain Tumor AI Diagnostic API
=================================
FastAPI server providing:
  - POST /predict/classify   → Tumor type classification (ResNet50, 4-channel MRI)
  - POST /predict/segment    → Tumor segmentation (U-Net, FLAIR+T1CE)
  - POST /predict/full       → Both classification + segmentation in one call
  - GET  /health             → Liveness check
  - GET  /models/status      → Which models are loaded

Models are loaded once at startup and reused across requests (singleton pattern).
"""

import os
import io
import time
import uuid
import logging
import shutil
import tempfile
from contextlib import asynccontextmanager
from typing import Optional

import cv2
import numpy as np
import nibabel as nib
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

# ─────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

# Avoid TensorFlow Lite pulling in JAX at import time. In some Python environments,
# JAX/ml_dtypes version skew can crash TensorFlow startup even though we don't use
# TFLite conversion in this API.
os.environ.setdefault("TF_LITE_DISABLE_JAX", "1")


def _tf_configure_like_notebook(tf) -> None:
    """Best-effort TF runtime config matching the Kaggle notebook inference."""
    try:
        for gpu in tf.config.list_physical_devices("GPU"):
            try:
                tf.config.experimental.set_memory_growth(gpu, True)
            except Exception:
                pass
    except Exception:
        pass

    # Mixed precision can change numerics slightly; enable by default on GPU.
    try:
        use_mp_env = os.getenv("TF_MIXED_PRECISION", "auto").strip().lower()
        gpus = []
        try:
            gpus = tf.config.list_physical_devices("GPU")
        except Exception:
            gpus = []

        enable = (use_mp_env in {"1", "true", "yes"}) or (use_mp_env == "auto" and len(gpus) > 0)
        if enable:
            tf.keras.mixed_precision.set_global_policy("mixed_float16")
    except Exception:
        pass

# ─────────────────────────────────────────────────────────────
# Config — override with environment variables
# ─────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_model_path(env_var: str, default_relative_path: str) -> str:
    path = os.getenv(env_var, default_relative_path)
    if not os.path.isabs(path):
        path = os.path.join(BASE_DIR, path)
    return path


CLASSIFICATION_MODEL_PATH = _resolve_model_path(
    "CLASSIFICATION_MODEL_PATH", "models/utsw_glioma_resnet50_final.keras"
)
SEGMENTATION_MODEL_PATH = _resolve_model_path(
    "SEGMENTATION_MODEL_PATH", "models/model_checkpoint.weights.h5"
)
GRADING_MODEL_PATH = _resolve_model_path(
    "GRADING_MODEL_PATH", "../grading/utsw_grade_efficientnetv2m_final (1).keras"
)

# Classification constants
CLF_IMG_SIZE       = (240, 240)
CLF_CLASS_NAMES    = ["ASTROCYTOMA", "GLIOBLASTOMA", "OLIGOASTROCYTOMA", "OLIGODENDROGLIOMA"]
CLF_NUM_SLICES     = 10
CLF_TTA_ROUNDS     = int(os.getenv("TTA_ROUNDS", "5"))      # lower for speed; 10 for accuracy

# Segmentation constants
SEG_IMG_SIZE       = 128
SEG_VOLUME_SLICES  = 32
SEG_VOLUME_START   = 60
SEGMENT_CLASSES    = {0: "NOT tumor", 1: "NECROTIC/CORE", 2: "EDEMA", 3: "ENHANCING"}

# Grading constants
GRD_IMG_SIZE       = (240, 240)
GRD_CLASS_NAMES    = ["Grade II", "Grade III", "Grade IV"]
GRD_NUM_SLICES     = int(os.getenv("GRADE_NUM_SLICES", "12"))
GRD_TTA_ROUNDS     = int(os.getenv("GRADE_TTA_ROUNDS", "1"))
GRD_BATCH_SIZE     = int(os.getenv("GRADE_BATCH_SIZE", "8"))

# ─────────────────────────────────────────────────────────────
# Model registry (populated at startup)
# ─────────────────────────────────────────────────────────────
models: dict = {}


def _load_keras_model_compat(tf, path: str, custom_objects: dict):
    """Load a Keras model saved either as a native .keras archive or legacy HDF5 file."""
    with open(path, "rb") as handle:
        signature = handle.read(8)

    if signature == b"\x89HDF\r\n\x1a\n":
        with tempfile.NamedTemporaryFile(suffix=".h5", delete=False) as tmp_file:
            tmp_path = tmp_file.name
        try:
            shutil.copyfile(path, tmp_path)
            return tf.keras.models.load_model(
                tmp_path, custom_objects=custom_objects, compile=False
            )
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    return tf.keras.models.load_model(path, custom_objects=custom_objects, compile=False)


def load_models():
    """Import TF inside the function so the module can be imported without TF for testing."""
    import tensorflow as tf
    from tensorflow.keras.layers import Layer
    import keras

    _tf_configure_like_notebook(tf)

    # ── Custom layers needed by classification model ──────────
    class RGBSlice(Layer):
        def call(self, x):
            return x[:, :, :, :3]

    class FlairSlice(Layer):
        def call(self, x):
            return tf.expand_dims(x[:, :, :, 3], axis=-1)

    # ── Custom loss needed by grading model ───────────────────
    @keras.saving.register_keras_serializable(package="GradeModel")
    class FocalLoss(keras.losses.Loss):
        def __init__(self, gamma=2.0, alpha=0.25, **kwargs):
            super().__init__(**kwargs)
            self.gamma = gamma
            self.alpha = alpha

        def call(self, y_true, y_pred):
            y_pred = tf.clip_by_value(y_pred, 1e-7, 1.0)
            cross_e = -y_true * tf.math.log(y_pred)
            pt = tf.reduce_sum(y_true * y_pred, axis=-1, keepdims=True)
            weight = self.alpha * tf.pow(1.0 - pt, self.gamma)
            return tf.reduce_mean(weight * cross_e)

        def get_config(self):
            base = super().get_config()
            base.update({"gamma": self.gamma, "alpha": self.alpha})
            return base

    # ── Custom metrics/losses needed by segmentation model ────
    from tensorflow.keras import backend as K

    def dice_coef(y_true, y_pred, smooth=1e-6):
        y_true = K.cast(y_true, "float32")
        y_pred = K.cast(y_pred, "float32")
        inputs = K.flatten(y_pred)
        targets = K.flatten(y_true)
        intersection = K.sum(inputs * targets)
        return (2.0 * intersection + smooth) / (K.sum(inputs) + K.sum(targets) + smooth)

    def dice_loss(y_true, y_pred):
        return 1.0 - dice_coef(y_true, y_pred)

    def _dice_class(cls):
        def _fn(y_true, y_pred, epsilon=1e-6):
            y_true = K.cast(y_true, "float32")
            y_pred = K.cast(y_pred, "float32")
            inter = K.sum(K.abs(y_true[:, :, :, cls] * y_pred[:, :, :, cls]))
            return (2.0 * inter) / (
                K.sum(K.square(y_true[:, :, :, cls])) +
                K.sum(K.square(y_pred[:, :, :, cls])) + epsilon
            )
        _fn.__name__ = f"dice_coef_class{cls}"
        return _fn

    def precision(y_true, y_pred):
        y_true = K.cast(y_true, "float32")
        y_pred = K.cast(y_pred, "float32")
        tp = K.sum(K.round(K.clip(y_true * y_pred, 0, 1)))
        pp = K.sum(K.round(K.clip(y_pred, 0, 1)))
        return tp / (pp + 1e-7)

    def sensitivity(y_true, y_pred):
        y_true = K.cast(y_true, "float32")
        y_pred = K.cast(y_pred, "float32")
        tp = K.sum(K.round(K.clip(y_true * y_pred, 0, 1)))
        pos = K.sum(K.round(K.clip(y_true, 0, 1)))
        return tp / (pos + 1e-7)

    def specificity(y_true, y_pred):
        y_true = K.cast(y_true, "float32")
        y_pred = K.cast(y_pred, "float32")
        tn = K.sum(K.round(K.clip((1 - y_true) * (1 - y_pred), 0, 1)))
        neg = K.sum(K.round(K.clip(1 - y_true, 0, 1)))
        return tn / (neg + 1e-7)

    seg_custom = {
        "dice_coef": dice_coef,
        "dice_loss": dice_loss,
        "dice_coef_necrotic": _dice_class(1),
        "dice_coef_edema": _dice_class(2),
        "dice_coef_enhancing": _dice_class(3),
        "precision": precision,
        "sensitivity": sensitivity,
        "specificity": specificity,
    }
    clf_custom = {"RGBSlice": RGBSlice, "FlairSlice": FlairSlice}
    grd_custom = {"FocalLoss": FocalLoss, "RGBSlice": RGBSlice, "FlairSlice": FlairSlice}

    loaded = {}

    # ── Classification ─────────────────────────────────────────
    if os.path.exists(CLASSIFICATION_MODEL_PATH):
        logger.info("Loading classification model …")
        loaded["classifier"] = _load_keras_model_compat(tf, CLASSIFICATION_MODEL_PATH, clf_custom)
        logger.info("✅ Classification model loaded")
    else:
        logger.warning(f"⚠️  Classification model NOT found at {CLASSIFICATION_MODEL_PATH}")

    # ── Segmentation ───────────────────────────────────────────
    if os.path.exists(SEGMENTATION_MODEL_PATH):
        logger.info("Loading segmentation model …")
        loaded["segmenter"] = _load_keras_model_compat(tf, SEGMENTATION_MODEL_PATH, seg_custom)
        logger.info("✅ Segmentation model loaded")
    else:
        logger.warning(f"⚠️  Segmentation model NOT found at {SEGMENTATION_MODEL_PATH}")

    # ── Grading ────────────────────────────────────────────────
    if os.path.exists(GRADING_MODEL_PATH):
        logger.info("Loading grading model …")
        loaded["grader"] = _load_keras_model_compat(tf, GRADING_MODEL_PATH, grd_custom)
        logger.info("✅ Grading model loaded")
    else:
        logger.warning(f"⚠️  Grading model NOT found at {GRADING_MODEL_PATH}")

    return loaded


# ─────────────────────────────────────────────────────────────
# Lifespan (replaces deprecated @app.on_event)
# ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up — loading models …")
    loaded = load_models()
    models.update(loaded)
    logger.info(f"Ready. Loaded models: {list(models.keys())}")
    yield
    logger.info("Shutting down.")


# ─────────────────────────────────────────────────────────────
# App
# ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="Brain Tumor AI Diagnostic API",
    description="Classification (ResNet50) + Segmentation (U-Net) on MRI NIfTI files",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production: ["http://localhost:3000"]
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────
# Pydantic response schemas
# ─────────────────────────────────────────────────────────────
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
    # mask_png_base64: raw PNG of the argmax mask preview, encoded as base64
    mask_png_base64: str
    # nifti_segmentation_base64: full 3D segmentation volume as NIfTI file (base64 encoded)
    nifti_segmentation_base64: str
    # Original volume dimensions for reconstruction
    original_shape: tuple[int, int, int]
    # Slices that were segmented
    segmented_slices: list[int]
    # Per-class pixel counts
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


# ─────────────────────────────────────────────────────────────
# Helper: save uploaded NIfTI bytes to temp file and load
# ─────────────────────────────────────────────────────────────
def _nifti_bytes_to_array(data: bytes) -> np.ndarray:
    """Write bytes to a temp file, load with nibabel, return fdata."""
    import tempfile
    suffix = ".nii.gz" if data[:2] == b'\x1f\x8b' else ".nii"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(data)
        tmp_path = f.name
    try:
        arr = nib.load(tmp_path).get_fdata()
    finally:
        os.unlink(tmp_path)
    return arr


# ─────────────────────────────────────────────────────────────
# Classification helpers
# ─────────────────────────────────────────────────────────────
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
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = np.stack([cv2.warpAffine(img[:, :, c], M, (w, h)) for c in range(4)], axis=-1)
    for c in range(4):
        img[:, :, c] = np.clip(img[:, :, c] * np.random.uniform(0.85, 1.15), 0, 1)
    return img


# ─────────────────────────────────────────────────────────────
# Grading helpers
# ─────────────────────────────────────────────────────────────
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
    from tensorflow.keras.applications.efficientnet_v2 import preprocess_input as effv2_preprocess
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
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = np.stack(
        [cv2.warpAffine(img[:, :, c], M, (w, h)) for c in range(img.shape[2])],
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

    # Build slices exactly like the notebook.
    X_patient, slice_indices = _build_grd_slices(volumes, seg_volume, GRD_NUM_SLICES)
    X = np.array(X_patient, dtype="float32")

    # Match notebook generator-based preprocessing.
    from tensorflow.keras.applications.efficientnet_v2 import preprocess_input as effv2_preprocess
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

    # Baseline prediction (kept for parity/debug; final decision uses TTA like the notebook).
    _ = model.predict(PlainGenerator(X), verbose=0)

    tta_all = []
    for _ in range(int(tta)):
        probs = model.predict(TTAGenerator(X), verbose=0)
        tta_all.append(probs)

    # Mean over rounds, then over slices (same as notebook).
    tta_probs = np.mean(tta_all, axis=0)           # (n_slices, 3)
    patient_probs = np.mean(tta_probs, axis=0)     # (3,)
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

    # TTA inference
    tta_rounds = []
    for _ in range(tta):
        X_aug = _preprocess_clf(np.array([_augment_clf(x) for x in X_patient]))
        tta_rounds.append(model.predict(X_aug, batch_size=32, verbose=0))

    tta_probs = np.mean(tta_rounds, axis=0)           # (n_slices, 4)
    patient_probs = np.mean(tta_probs, axis=0)        # (4,)
    patient_pred = int(np.argmax(patient_probs))
    confidence = float(patient_probs[patient_pred] * 100)

    slice_predictions = []
    for i, (z_idx, s_probs) in enumerate(zip(slice_indices, tta_probs)):
        s_pred = int(np.argmax(s_probs))
        slice_predictions.append(SlicePrediction(
            slice_number=i + 1,
            z_index=int(z_idx),
            predicted_class=CLF_CLASS_NAMES[s_pred],
            confidence=round(float(s_probs[s_pred] * 100), 2),
            class_probabilities={
                cls: round(float(s_probs[j] * 100), 2)
                for j, cls in enumerate(CLF_CLASS_NAMES)
            },
        ))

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


# ─────────────────────────────────────────────────────────────
# Segmentation helpers
# ─────────────────────────────────────────────────────────────
def run_segmentation(
    flair_volume: np.ndarray,
    t1ce_volume: np.ndarray,
    patient_id: Optional[str] = None,
    slice_indices: Optional[list[int]] = None,
) -> SegmentationResult:
    import base64
    import tempfile

    if "segmenter" not in models:
        raise HTTPException(503, "Segmentation model not loaded")

    model = models["segmenter"]
    t0 = time.time()
    request_id = str(uuid.uuid4())

    depth = flair_volume.shape[2]
    
    # If no slice indices provided, use default range
    if slice_indices is None:
        start_slice = min(SEG_VOLUME_START, depth - 1)
        end_slice = min(start_slice + SEG_VOLUME_SLICES, depth)
        slice_indices = list(range(start_slice, end_slice))
    else:
        # Validate and filter slice indices
        slice_indices = [s for s in slice_indices if 0 <= s < depth]
        if not slice_indices:
            raise HTTPException(400, f"No valid slice indices provided (volume depth: {depth})")
        slice_indices = sorted(slice_indices)

    # Initialize full volume with zeros (same shape as input)
    full_segmentation = np.zeros((flair_volume.shape[0], flair_volume.shape[1], depth), dtype=np.uint8)
    
    all_masks = []
    region_pixel_counts = {cls_name: 0 for cls_name in SEGMENT_CLASSES.values()}

    for z in slice_indices:
        flair_sl = cv2.resize(flair_volume[:, :, z], (SEG_IMG_SIZE, SEG_IMG_SIZE))
        t1ce_sl  = cv2.resize(t1ce_volume[:, :, z], (SEG_IMG_SIZE, SEG_IMG_SIZE))

        # Normalize each channel
        for sl in [flair_sl, t1ce_sl]:
            mn, mx = sl.min(), sl.max()
            if mx > mn:
                sl[:] = (sl - mn) / (mx - mn)

        inp = np.stack([flair_sl, t1ce_sl], axis=-1)[np.newaxis]  # (1, 128, 128, 2)
        pred = model.predict(inp, verbose=0)
        mask = np.argmax(pred[0], axis=-1).astype(np.uint8)       # (128, 128)
        
        # Resize mask back to original slice dimensions
        mask_resized = cv2.resize(mask, (flair_volume.shape[1], flair_volume.shape[0]), interpolation=cv2.INTER_NEAREST)
        
        # Place in full volume at correct z position
        full_segmentation[:, :, z] = mask_resized
        
        all_masks.append(mask)

        for class_idx, class_name in SEGMENT_CLASSES.items():
            region_pixel_counts[class_name] += int(np.sum(mask_resized == class_idx))

    # Stack into a volume for preview: (slices, H, W)
    mask_volume = np.stack(all_masks, axis=0)

    # Create a colour composite of the middle segmented slice for preview
    mid = mask_volume[len(all_masks) // 2]
    colour_map = np.zeros((*mid.shape, 3), dtype=np.uint8)
    colour_map[mid == 1] = [255, 0,   0  ]   # Necrotic — red
    colour_map[mid == 2] = [255, 255, 0  ]   # Edema    — yellow
    colour_map[mid == 3] = [0,   255, 0  ]   # Enhancing — green

    _, buf = cv2.imencode(".png", colour_map)
    mask_b64 = base64.b64encode(buf.tobytes()).decode("utf-8")

    # Save full segmentation volume as NIfTI file (base64 encoded)
    nifti_img = nib.Nifti1Image(full_segmentation, np.eye(4))
    
    # Save to temporary file first (nibabel doesn't support BytesIO directly)
    import tempfile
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


# ─────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "loaded_models": list(models.keys())}


@app.get("/models/status", tags=["System"])
def model_status():
    return {
        "classification": "loaded" if "classifier" in models else "not_loaded",
        "segmentation":   "loaded" if "segmenter"  in models else "not_loaded",
        "grading":        "loaded" if "grader" in models else "not_loaded",
    }


@app.post("/predict/grade", response_model=GradingResult, tags=["Inference"])
async def predict_grade(
    t1_file:    UploadFile = File(..., description="T1-weighted NIfTI (.nii or .nii.gz)"),
    t1ce_file:  UploadFile = File(..., description="T1 contrast-enhanced NIfTI"),
    t2_file:    UploadFile = File(..., description="T2-weighted NIfTI"),
    flair_file: UploadFile = File(..., description="FLAIR NIfTI"),
    seg_file:   Optional[UploadFile] = File(None, description="Segmentation mask NIfTI (optional — improves slice selection)"),
    patient_id: Optional[str] = Form(None),
    tta_rounds: int = Form(1),
):
    """Predict tumor grade (Grade II / Grade III / Grade IV) from 4-modality MRI.

    Note: `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    if "grader" not in models:
        raise HTTPException(503, "Grading model not loaded — check model path")

    try:
        volumes = {
            "brain_t1":    _nifti_bytes_to_array(await t1_file.read()),
            "brain_t1ce":  _nifti_bytes_to_array(await t1ce_file.read()),
            "brain_t2":    _nifti_bytes_to_array(await t2_file.read()),
            "brain_flair": _nifti_bytes_to_array(await flair_file.read()),
        }
        seg_vol = _nifti_bytes_to_array(await seg_file.read()) if seg_file else None
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    # Always use TTA=1 for fast API response (ignore client-provided value).
    return run_grading(volumes, seg_vol, patient_id, tta=1)


@app.post("/predict/classify", response_model=ClassificationResult, tags=["Inference"])
async def predict_classify(
    t1_file:    UploadFile = File(..., description="T1-weighted NIfTI (.nii or .nii.gz)"),
    t1ce_file:  UploadFile = File(..., description="T1 contrast-enhanced NIfTI"),
    t2_file:    UploadFile = File(..., description="T2-weighted NIfTI"),
    flair_file: UploadFile = File(..., description="FLAIR NIfTI"),
    seg_file:   Optional[UploadFile] = File(None, description="Segmentation mask NIfTI (optional — improves slice selection)"),
    patient_id: Optional[str] = Form(None),
    tta_rounds: int = Form(1),
):
    """
    Classify tumor type from 4-modality MRI.
    Returns predicted class (ASTROCYTOMA / GLIOBLASTOMA / OLIGOASTROCYTOMA / OLIGODENDROGLIOMA)
    with per-class probabilities and per-slice breakdown.

    Note: `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    if "classifier" not in models:
        raise HTTPException(503, "Classification model not loaded — check model path")

    try:
        volumes = {
            "brain_t1":    _nifti_bytes_to_array(await t1_file.read()),
            "brain_t1ce":  _nifti_bytes_to_array(await t1ce_file.read()),
            "brain_t2":    _nifti_bytes_to_array(await t2_file.read()),
            "brain_flair": _nifti_bytes_to_array(await flair_file.read()),
        }
        seg_vol = _nifti_bytes_to_array(await seg_file.read()) if seg_file else None
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    # Always use TTA=1 for fast API response (ignore client-provided value).
    return run_classification(volumes, seg_vol, patient_id, tta=1)


@app.post("/predict/segment", response_model=SegmentationResult, tags=["Inference"])
async def predict_segment(
    flair_file: UploadFile = File(..., description="FLAIR NIfTI (.nii or .nii.gz)"),
    t1ce_file:  UploadFile = File(..., description="T1 contrast-enhanced NIfTI"),
    patient_id: Optional[str] = Form(None),
    slice_numbers: Optional[str] = Form(None, description="Comma-separated list of slice indices"),
):
    """
    Segment tumor sub-regions (Necrotic Core / Edema / Enhancing Tumor) on specified slices.
    Returns segmentation PNG preview and full NIfTI file with segmentation.
    
    Parameters:
      - flair_file: FLAIR MRI scan
      - t1ce_file: T1 contrast-enhanced MRI scan
      - patient_id: Patient identifier (optional)
      - slice_numbers: Comma-separated slice indices (e.g., '30,35,40,45,50')
                       If omitted, uses default slices 60-91
    """
    if "segmenter" not in models:
        raise HTTPException(503, "Segmentation model not loaded — check model path")

    try:
        flair_vol = _nifti_bytes_to_array(await flair_file.read())
        t1ce_vol  = _nifti_bytes_to_array(await t1ce_file.read())
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI files: {e}")

    # Parse slice numbers if provided
    slice_indices = None
    if slice_numbers:
        try:
            slice_indices = [int(s.strip()) for s in slice_numbers.split(",")]
        except ValueError:
            raise HTTPException(400, f"Invalid slice_numbers format. Expected comma-separated integers, got: {slice_numbers}")

    return run_segmentation(flair_vol, t1ce_vol, patient_id, slice_indices=slice_indices)


@app.post("/predict/full", response_model=FullDiagnosticResult, tags=["Inference"])
async def predict_full(
    t1_file:    UploadFile = File(...),
    t1ce_file:  UploadFile = File(...),
    t2_file:    UploadFile = File(...),
    flair_file: UploadFile = File(...),
    seg_file:   Optional[UploadFile] = File(None),
    patient_id: Optional[str] = Form(None),
    tta_rounds: int = Form(1),
    slice_numbers: Optional[str] = Form(None, description="Comma-separated slice indices for segmentation"),
):
    """Run classification + grading + segmentation in a single request.

    Note: `tta_rounds` is accepted for compatibility but ignored; the API always uses TTA=1.
    """
    t0 = time.time()
    request_id = str(uuid.uuid4())

    try:
        t1_bytes    = await t1_file.read()
        t1ce_bytes  = await t1ce_file.read()
        t2_bytes    = await t2_file.read()
        flair_bytes = await flair_file.read()
        seg_bytes   = await seg_file.read() if seg_file else None
    except Exception as e:
        raise HTTPException(400, f"Failed to read uploaded files: {e}")

    try:
        volumes = {
            "brain_t1":    _nifti_bytes_to_array(t1_bytes),
            "brain_t1ce":  _nifti_bytes_to_array(t1ce_bytes),
            "brain_t2":    _nifti_bytes_to_array(t2_bytes),
            "brain_flair": _nifti_bytes_to_array(flair_bytes),
        }
        seg_vol    = _nifti_bytes_to_array(seg_bytes) if seg_bytes else None
        flair_vol  = volumes["brain_flair"]
        t1ce_vol   = volumes["brain_t1ce"]
    except Exception as e:
        raise HTTPException(400, f"Failed to load NIfTI data: {e}")

    # Always use TTA=1 for fast API response (ignore client-provided value).
    clf_result = run_classification(volumes, seg_vol, patient_id, tta=1)

    grd_result = run_grading(volumes, seg_vol, patient_id, tta=1)
    
    # Parse slice numbers for segmentation if provided
    slice_indices = None
    if slice_numbers:
        try:
            slice_indices = [int(s.strip()) for s in slice_numbers.split(",")]
        except ValueError:
            raise HTTPException(400, f"Invalid slice_numbers format. Expected comma-separated integers, got: {slice_numbers}")
    
    seg_result = run_segmentation(flair_vol, t1ce_vol, patient_id, slice_indices=slice_indices)

    return FullDiagnosticResult(
        request_id=request_id,
        patient_id=patient_id,
        classification=clf_result,
        grading=grd_result,
        segmentation=seg_result,
        processing_time_seconds=round(time.time() - t0, 3),
    )