# Brain Tumor API — Inputs & Outputs

This server exposes FastAPI endpoints for:
- Tumor type classification
- Tumor grade prediction
- Tumor segmentation
- A combined “full diagnosis” endpoint

All inference endpoints accept NIfTI uploads (`.nii` / `.nii.gz`) via **multipart/form-data**.

## Run the Server

Because this project folder contains a space in `Model Server`, run the API from that directory:

```bash
cd "Model Server"
pip install -r brain_tumor_api/requirements.txt
python -m uvicorn brain_tumor_api.main:app --host 127.0.0.1 --port 8002
```

Interactive docs (Swagger UI):
- http://127.0.0.1:8002/docs

## Model Paths (Environment Variables)

Defaults are defined in `brain_tumor_api/config.py`. Override if needed:

Windows (cmd):
```cmd
set CLASSIFICATION_MODEL_PATH=C:\path\to\utsw_glioma_resnet50_final.keras
set SEGMENTATION_MODEL_PATH=C:\path\to\model_checkpoint.weights.h5
set GRADING_MODEL_PATH=C:\path\to\utsw_grade_efficientnetv2m_final (1).keras
```

## Important Note: `tta_rounds` is Ignored

For consistent and fast API response time, the server **always runs inference with** `tta_rounds = 1`.

The request field is still accepted for backward compatibility, but its value does not change runtime behavior.

---

# Endpoints

## 1) GET `/health`

### Output
```json
{
  "status": "ok",
  "loaded_models": ["classifier", "segmenter", "grader"]
}
```

---

## 2) GET `/models/status`

### Output
```json
{
  "classification": "loaded",
  "segmentation": "loaded",
  "grading": "loaded"
}
```

---

## 3) POST `/predict/classify`

### Input (multipart/form-data)

Files:
- `t1_file` (required) — T1 NIfTI
- `t1ce_file` (required) — T1CE NIfTI
- `t2_file` (required) — T2 NIfTI
- `flair_file` (required) — FLAIR NIfTI
- `seg_file` (optional) — segmentation mask NIfTI (improves slice selection)

Form fields:
- `patient_id` (optional)
- `tta_rounds` (optional; ignored; always uses 1)

### Output (JSON)

`ClassificationResult`:
- `predicted_class`: one of `ASTROCYTOMA`, `GLIOBLASTOMA`, `OLIGOASTROCYTOMA`, `OLIGODENDROGLIOMA`
- `confidence`: percent (0–100)
- `class_probabilities`: percent per class (0–100)
- `slice_predictions`: list of per-slice predictions
- `tta_rounds_used`: will be `1`

Example (truncated):
```json
{
  "request_id": "...",
  "patient_id": "BT0001",
  "predicted_class": "GLIOBLASTOMA",
  "confidence": 91.2,
  "class_probabilities": {
    "ASTROCYTOMA": 1.1,
    "GLIOBLASTOMA": 91.2,
    "OLIGOASTROCYTOMA": 3.4,
    "OLIGODENDROGLIOMA": 4.3
  },
  "slice_predictions": [
    {
      "slice_number": 1,
      "z_index": 80,
      "predicted_class": "GLIOBLASTOMA",
      "confidence": 88.5,
      "class_probabilities": {"ASTROCYTOMA": 2.0, "GLIOBLASTOMA": 88.5, "OLIGOASTROCYTOMA": 4.1, "OLIGODENDROGLIOMA": 5.4}
    }
  ],
  "processing_time_seconds": 1.234,
  "tta_rounds_used": 1
}
```

---

## 4) POST `/predict/grade`

### Input (multipart/form-data)

Same as `/predict/classify`:

Files:
- `t1_file`, `t1ce_file`, `t2_file`, `flair_file` (required)
- `seg_file` (optional)

Form fields:
- `patient_id` (optional)
- `tta_rounds` (optional; ignored; always uses 1)

### Output (JSON)

`GradingResult`:
- `predicted_class`: `Grade II` / `Grade III` / `Grade IV`
- `confidence`: percent (0–100)
- `class_probabilities`: percent per grade (0–100)
- `slice_predictions`: list of per-slice predictions
- `tta_rounds_used`: will be `1`

---

## 5) POST `/predict/segment`

### Input (multipart/form-data)

Files:
- `flair_file` (required) — FLAIR NIfTI
- `t1ce_file` (required) — T1CE NIfTI

Form fields:
- `patient_id` (optional)
- `slice_numbers` (optional) — comma-separated slice indices (e.g. `"60,61,62"`)

### Output (JSON)

`SegmentationResult` includes:
- `mask_png_base64`: base64 PNG preview (argmax mask)
- `nifti_segmentation_base64`: base64-encoded NIfTI of the full 3D segmentation
- `region_stats`: pixel counts per region

Note: this response can be large due to base64 fields.

---

## 6) POST `/predict/full`

Runs classification + grading + segmentation in one request.

### Input (multipart/form-data)

Files:
- `t1_file`, `t1ce_file`, `t2_file`, `flair_file` (required)
- `seg_file` (optional)

Form fields:
- `patient_id` (optional)
- `tta_rounds` (optional; ignored; always uses 1)
- `slice_numbers` (optional) — comma-separated slice indices for segmentation only

### Output (JSON)

`FullDiagnosticResult`:
- `classification`: `ClassificationResult`
- `grading`: `GradingResult`
- `segmentation`: `SegmentationResult`

---

# cURL Examples

## Grade
```bash
curl -X POST "http://127.0.0.1:8002/predict/grade" \
  -F "t1_file=@/path/brain_t1.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "t2_file=@/path/brain_t2.nii.gz" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "patient_id=BT0001"
```

## Full
```bash
curl -X POST "http://127.0.0.1:8002/predict/full" \
  -F "t1_file=@/path/brain_t1.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "t2_file=@/path/brain_t2.nii.gz" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "patient_id=BT0001"
```

# Node.js Client

Your Node helper wraps these endpoints and uses file paths on disk.

```bash
npm install form-data node-fetch@2
```

```js
const { fullDiagnosis, gradeTumor } = require('./brain_tumor_api_client');

const result = await fullDiagnosis({
  t1:    '/data/BT0001/brain_t1.nii.gz',
  t1ce:  '/data/BT0001/brain_t1ce.nii.gz',
  t2:    '/data/BT0001/brain_t2.nii.gz',
  flair: '/data/BT0001/brain_flair.nii.gz',
  patientId: 'BT0001',
});

console.log(result.classification.predicted_class);
console.log(result.grading.predicted_class);

const grade = await gradeTumor({
  t1:    '/data/BT0001/brain_t1.nii.gz',
  t1ce:  '/data/BT0001/brain_t1ce.nii.gz',
  t2:    '/data/BT0001/brain_t2.nii.gz',
  flair: '/data/BT0001/brain_flair.nii.gz',
  patientId: 'BT0001',
});
console.log(grade.predicted_class);
```

# Troubleshooting

- **"Model not loaded"**: check `GET /models/status` and verify the model paths.
- **Port already in use**: change port, e.g. `--port 8001`.
- **First request is slow**: expected; TensorFlow warms up.
