import logging
import os
import shutil
import tempfile
from contextlib import asynccontextmanager


from fastapi import FastAPI

from .config import (
    CLASSIFICATION_MODEL_PATH,
    GRADING_MODEL_PATH,
    SEGMENTATION_MODEL_PATH,
)

logger = logging.getLogger(__name__)

# Populated at startup and reused by inference functions.
models: dict = {}


def configure_tensorflow_runtime(tf) -> None:
    """Best-effort TF runtime config matching the Kaggle notebook inference."""
    try:
        for gpu in tf.config.list_physical_devices("GPU"):
            try:
                tf.config.experimental.set_memory_growth(gpu, True)
            except Exception:
                pass
    except Exception:
        pass

    try:
        use_mp_env = os.getenv("TF_MIXED_PRECISION", "auto").strip().lower()
        try:
            gpus = tf.config.list_physical_devices("GPU")
        except Exception:
            gpus = []

        enable = (use_mp_env in {"1", "true", "yes"}) or (
            use_mp_env == "auto" and len(gpus) > 0
        )
        if enable:
            tf.keras.mixed_precision.set_global_policy("mixed_float16")
    except Exception:
        pass


def load_keras_model_compat(tf, path: str, custom_objects: dict):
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
    import keras
    import tensorflow as tf
    from tensorflow.keras.layers import Layer

    configure_tensorflow_runtime(tf)

    class RGBSlice(Layer):
        def call(self, x):
            return x[:, :, :, :3]

    class FlairSlice(Layer):
        def call(self, x):
            return tf.expand_dims(x[:, :, :, 3], axis=-1)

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

    from tensorflow.keras import backend as K

    def dice_coef(y_true, y_pred, smooth=1e-6):
        y_true = K.cast(y_true, "float32")
        y_pred = K.cast(y_pred, "float32")
        inputs = K.flatten(y_pred)
        targets = K.flatten(y_true)
        intersection = K.sum(inputs * targets)
        return (2.0 * intersection + smooth) / (
            K.sum(inputs) + K.sum(targets) + smooth
        )

    def dice_loss(y_true, y_pred):
        return 1.0 - dice_coef(y_true, y_pred)

    def _dice_class(cls):
        def _fn(y_true, y_pred, epsilon=1e-6):
            y_true = K.cast(y_true, "float32")
            y_pred = K.cast(y_pred, "float32")
            inter = K.sum(K.abs(y_true[:, :, :, cls] * y_pred[:, :, :, cls]))
            return (2.0 * inter) / (
                K.sum(K.square(y_true[:, :, :, cls]))
                + K.sum(K.square(y_pred[:, :, :, cls]))
                + epsilon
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
    grd_custom = {
        "FocalLoss": FocalLoss,
        "RGBSlice": RGBSlice,
        "FlairSlice": FlairSlice,
    }

    loaded = {}

    if os.path.exists(CLASSIFICATION_MODEL_PATH):
        logger.info("Loading classification model ...")
        loaded["classifier"] = load_keras_model_compat(
            tf, CLASSIFICATION_MODEL_PATH, clf_custom
        )
        logger.info("Classification model loaded")
    else:
        logger.warning("Classification model NOT found at %s", CLASSIFICATION_MODEL_PATH)

    if os.path.exists(SEGMENTATION_MODEL_PATH):
        logger.info("Loading segmentation model ...")
        loaded["segmenter"] = load_keras_model_compat(
            tf, SEGMENTATION_MODEL_PATH, seg_custom
        )
        logger.info("Segmentation model loaded")
    else:
        logger.warning("Segmentation model NOT found at %s", SEGMENTATION_MODEL_PATH)

    if os.path.exists(GRADING_MODEL_PATH):
        logger.info("Loading grading model ...")
        loaded["grader"] = load_keras_model_compat(tf, GRADING_MODEL_PATH, grd_custom)
        logger.info("Grading model loaded")
    else:
        logger.warning("Grading model NOT found at %s", GRADING_MODEL_PATH)

    return loaded


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up - loading models ...")
    loaded = load_models()
    models.update(loaded)
    logger.info("Ready. Loaded models: %s", list(models.keys()))
    yield
    logger.info("Shutting down.")
