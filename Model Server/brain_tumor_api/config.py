import os


# Avoid TensorFlow Lite pulling in JAX at import time. In some Python environments,
# JAX/ml_dtypes version skew can crash TensorFlow startup even though we don't use
# TFLite conversion in this API.
os.environ.setdefault("TF_LITE_DISABLE_JAX", "1")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def resolve_model_path(env_var: str, default_relative_path: str) -> str:
    path = os.getenv(env_var, default_relative_path)
    if not os.path.isabs(path):
        path = os.path.join(BASE_DIR, path)
    return path


CLASSIFICATION_MODEL_PATH = resolve_model_path(
    "CLASSIFICATION_MODEL_PATH", "models/utsw_glioma_resnet50_final.keras"
)
SEGMENTATION_MODEL_PATH = resolve_model_path(
    "SEGMENTATION_MODEL_PATH", "models/model_checkpoint.weights.h5"
)
GRADING_MODEL_PATH = resolve_model_path(
    "GRADING_MODEL_PATH", "../grading/utsw_grade_efficientnetv2m_final (1).keras"
)

# Classification constants
CLF_IMG_SIZE = (240, 240)
CLF_CLASS_NAMES = [
    "ASTROCYTOMA",
    "GLIOBLASTOMA",
    "OLIGOASTROCYTOMA",
    "OLIGODENDROGLIOMA",
]
CLF_NUM_SLICES = 10
CLF_TTA_ROUNDS = int(os.getenv("TTA_ROUNDS", "5"))

# Segmentation constants
SEG_IMG_SIZE = 128
SEG_VOLUME_SLICES = 32
SEG_VOLUME_START = 60
SEGMENT_CLASSES = {0: "NOT tumor", 1: "NECROTIC/CORE", 2: "EDEMA", 3: "ENHANCING"}

# Grading constants
GRD_IMG_SIZE = (240, 240)
GRD_CLASS_NAMES = ["Grade II", "Grade III", "Grade IV"]
GRD_NUM_SLICES = int(os.getenv("GRADE_NUM_SLICES", "12"))
GRD_TTA_ROUNDS = int(os.getenv("GRADE_TTA_ROUNDS", "1"))
GRD_BATCH_SIZE = int(os.getenv("GRADE_BATCH_SIZE", "8"))
