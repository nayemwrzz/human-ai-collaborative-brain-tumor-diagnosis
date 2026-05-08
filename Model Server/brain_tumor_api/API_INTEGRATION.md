# Brain Tumor API Integration Guide

This document describes how to call the `brain_tumor_api` FastAPI server from a frontend or backend client.

Base URL examples:

```text
http://127.0.0.1:8000
http://127.0.0.1:8002
```

Interactive API documentation:

```text
GET /docs
GET /redoc
```

All inference endpoints use `multipart/form-data` because they upload MRI NIfTI files.

Supported file format:

```text
.nii
.nii.gz
```

Important behavior:

- `tta_rounds` is accepted by classification, grading, and full diagnosis endpoints for compatibility.
- The API currently ignores the client value and always runs with `tta=1`.
- Large responses are expected from segmentation endpoints because they return base64-encoded image/NIfTI data.

---

## Server Startup

Run from the `Model Server` directory:

```bash
cd "Model Server"
python -m uvicorn brain_tumor_api.main:app --host 127.0.0.1 --port 8002
```

Then open:

```text
http://127.0.0.1:8002/docs
```

---

## Common Frontend Upload Rules

Use `FormData`.

Do not manually set the `Content-Type` header when using `fetch` with `FormData`. The browser will set the correct multipart boundary.

Example:

```ts
const formData = new FormData();
formData.append("t1_file", t1File);
formData.append("t1ce_file", t1ceFile);
formData.append("t2_file", t2File);
formData.append("flair_file", flairFile);
formData.append("patient_id", "BT0001");

const response = await fetch("http://127.0.0.1:8002/predict/classify", {
  method: "POST",
  body: formData,
});

if (!response.ok) {
  const error = await response.json();
  throw new Error(error.detail ?? "API request failed");
}

const result = await response.json();
```

---

## Error Response Format

FastAPI errors usually return:

```json
{
  "detail": "Error message here"
}
```

Common status codes:

```text
400 - Invalid file, invalid NIfTI data, or invalid slice_numbers
422 - Missing required multipart fields
503 - Requested model is not loaded
```

---

## 1. Health Check

Checks whether the server is alive.

```http
GET /health
```

Request body:

```text
None
```

Example response:

```json
{
  "status": "ok",
  "loaded_models": ["classifier", "segmenter", "grader"]
}
```

Frontend example:

```ts
const response = await fetch("http://127.0.0.1:8002/health");
const data = await response.json();
```

---

## 2. Model Status

Checks which AI models were loaded at startup.

```http
GET /models/status
```

Request body:

```text
None
```

Example response:

```json
{
  "classification": "loaded",
  "segmentation": "loaded",
  "grading": "loaded"
}
```

Possible values:

```text
loaded
not_loaded
```

Frontend example:

```ts
const response = await fetch("http://127.0.0.1:8002/models/status");
const data = await response.json();
```

---

## 3. Tumor Type Classification

Predicts tumor type from four MRI modalities.

```http
POST /predict/classify
Content-Type: multipart/form-data
```

### Request Payload

Required files:

| Field | Type | Description |
| --- | --- | --- |
| `t1_file` | File | T1-weighted NIfTI file |
| `t1ce_file` | File | T1 contrast-enhanced NIfTI file |
| `t2_file` | File | T2-weighted NIfTI file |
| `flair_file` | File | FLAIR NIfTI file |

Optional files:

| Field | Type | Description |
| --- | --- | --- |
| `seg_file` | File | Segmentation mask NIfTI. Improves slice selection if available. |

Optional form fields:

| Field | Type | Description |
| --- | --- | --- |
| `patient_id` | string | Patient/case identifier |
| `tta_rounds` | number | Accepted but ignored. API always uses `1`. |

### JavaScript FormData Example

```ts
async function classifyTumor(params: {
  apiBaseUrl: string;
  t1File: File;
  t1ceFile: File;
  t2File: File;
  flairFile: File;
  segFile?: File;
  patientId?: string;
}) {
  const formData = new FormData();
  formData.append("t1_file", params.t1File);
  formData.append("t1ce_file", params.t1ceFile);
  formData.append("t2_file", params.t2File);
  formData.append("flair_file", params.flairFile);

  if (params.segFile) formData.append("seg_file", params.segFile);
  if (params.patientId) formData.append("patient_id", params.patientId);

  formData.append("tta_rounds", "1");

  const response = await fetch(`${params.apiBaseUrl}/predict/classify`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail ?? "Classification failed");
  }

  return response.json();
}
```

### Example cURL

```bash
curl -X POST "http://127.0.0.1:8002/predict/classify" \
  -F "t1_file=@/path/brain_t1.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "t2_file=@/path/brain_t2.nii.gz" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "patient_id=BT0001"
```

### Response

```json
{
  "request_id": "5e6a6b3c-6f52-4af0-a7b8-fdb0f5f15511",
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
      "class_probabilities": {
        "ASTROCYTOMA": 2.0,
        "GLIOBLASTOMA": 88.5,
        "OLIGOASTROCYTOMA": 4.1,
        "OLIGODENDROGLIOMA": 5.4
      }
    }
  ],
  "processing_time_seconds": 1.234,
  "tta_rounds_used": 1
}
```

Possible `predicted_class` values:

```text
ASTROCYTOMA
GLIOBLASTOMA
OLIGOASTROCYTOMA
OLIGODENDROGLIOMA
```

---

## 4. Tumor Grade Prediction

Predicts tumor grade from four MRI modalities.

```http
POST /predict/grade
Content-Type: multipart/form-data
```

### Request Payload

Required files:

| Field | Type | Description |
| --- | --- | --- |
| `t1_file` | File | T1-weighted NIfTI file |
| `t1ce_file` | File | T1 contrast-enhanced NIfTI file |
| `t2_file` | File | T2-weighted NIfTI file |
| `flair_file` | File | FLAIR NIfTI file |

Optional files:

| Field | Type | Description |
| --- | --- | --- |
| `seg_file` | File | Segmentation mask NIfTI. Improves slice selection if available. |

Optional form fields:

| Field | Type | Description |
| --- | --- | --- |
| `patient_id` | string | Patient/case identifier |
| `tta_rounds` | number | Accepted but ignored. API always uses `1`. |

### JavaScript FormData Example

```ts
async function gradeTumor(params: {
  apiBaseUrl: string;
  t1File: File;
  t1ceFile: File;
  t2File: File;
  flairFile: File;
  segFile?: File;
  patientId?: string;
}) {
  const formData = new FormData();
  formData.append("t1_file", params.t1File);
  formData.append("t1ce_file", params.t1ceFile);
  formData.append("t2_file", params.t2File);
  formData.append("flair_file", params.flairFile);

  if (params.segFile) formData.append("seg_file", params.segFile);
  if (params.patientId) formData.append("patient_id", params.patientId);

  formData.append("tta_rounds", "1");

  const response = await fetch(`${params.apiBaseUrl}/predict/grade`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail ?? "Grading failed");
  }

  return response.json();
}
```

### Example cURL

```bash
curl -X POST "http://127.0.0.1:8002/predict/grade" \
  -F "t1_file=@/path/brain_t1.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "t2_file=@/path/brain_t2.nii.gz" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "patient_id=BT0001"
```

### Response

```json
{
  "request_id": "3704ef8a-f14d-4a12-8b45-7dbd603e78f3",
  "patient_id": "BT0001",
  "predicted_class": "Grade IV",
  "confidence": 89.7,
  "class_probabilities": {
    "Grade II": 2.1,
    "Grade III": 8.2,
    "Grade IV": 89.7
  },
  "slice_predictions": [
    {
      "slice_number": 1,
      "z_index": 80,
      "predicted_class": "Grade IV",
      "confidence": 90.4,
      "class_probabilities": {
        "Grade II": 1.8,
        "Grade III": 7.8,
        "Grade IV": 90.4
      }
    }
  ],
  "processing_time_seconds": 1.456,
  "tta_rounds_used": 1
}
```

Possible `predicted_class` values:

```text
Grade II
Grade III
Grade IV
```

---

## 5. Tumor Segmentation

Segments tumor sub-regions using FLAIR and T1CE MRI files.

```http
POST /predict/segment
Content-Type: multipart/form-data
```

### Request Payload

Required files:

| Field | Type | Description |
| --- | --- | --- |
| `flair_file` | File | FLAIR NIfTI file |
| `t1ce_file` | File | T1 contrast-enhanced NIfTI file |

Optional form fields:

| Field | Type | Description |
| --- | --- | --- |
| `patient_id` | string | Patient/case identifier |
| `slice_numbers` | string | Comma-separated slice indices, for example `60,65,70`. If omitted, server uses default slices. |

### JavaScript FormData Example

```ts
async function segmentTumor(params: {
  apiBaseUrl: string;
  flairFile: File;
  t1ceFile: File;
  patientId?: string;
  sliceNumbers?: number[];
}) {
  const formData = new FormData();
  formData.append("flair_file", params.flairFile);
  formData.append("t1ce_file", params.t1ceFile);

  if (params.patientId) formData.append("patient_id", params.patientId);
  if (params.sliceNumbers?.length) {
    formData.append("slice_numbers", params.sliceNumbers.join(","));
  }

  const response = await fetch(`${params.apiBaseUrl}/predict/segment`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail ?? "Segmentation failed");
  }

  return response.json();
}
```

### Example cURL

```bash
curl -X POST "http://127.0.0.1:8002/predict/segment" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "patient_id=BT0001" \
  -F "slice_numbers=60,65,70,75,80"
```

### Response

```json
{
  "request_id": "a37cc81a-cc3a-47da-98dd-161ad4710483",
  "patient_id": "BT0001",
  "mask_png_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
  "nifti_segmentation_base64": "H4sIAAAAAAAC...",
  "original_shape": [240, 240, 155],
  "segmented_slices": [60, 65, 70, 75, 80],
  "region_stats": {
    "NOT tumor": {
      "pixel_count": 8800000,
      "percentage": 98.55
    },
    "NECROTIC/CORE": {
      "pixel_count": 32000,
      "percentage": 0.36
    },
    "EDEMA": {
      "pixel_count": 68000,
      "percentage": 0.76
    },
    "ENHANCING": {
      "pixel_count": 29000,
      "percentage": 0.33
    }
  },
  "processing_time_seconds": 2.321,
  "num_slices_segmented": 5
}
```

Segmentation class names:

```text
NOT tumor
NECROTIC/CORE
EDEMA
ENHANCING
```

### Displaying the PNG Preview in Frontend

The `mask_png_base64` value is raw base64 PNG data.

```tsx
function SegmentationPreview({ maskPngBase64 }: { maskPngBase64: string }) {
  return (
    <img
      src={`data:image/png;base64,${maskPngBase64}`}
      alt="Segmentation preview"
    />
  );
}
```

### Downloading the NIfTI Result in Frontend

```ts
function downloadBase64File(base64: string, filename: string, mimeType: string) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);

  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }

  const blob = new Blob([bytes], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

downloadBase64File(
  result.nifti_segmentation_base64,
  "segmentation_result.nii.gz",
  "application/gzip"
);
```

---

## 6. Full Diagnosis

Runs classification, grading, and segmentation in one request.

```http
POST /predict/full
Content-Type: multipart/form-data
```

### Request Payload

Required files:

| Field | Type | Description |
| --- | --- | --- |
| `t1_file` | File | T1-weighted NIfTI file |
| `t1ce_file` | File | T1 contrast-enhanced NIfTI file |
| `t2_file` | File | T2-weighted NIfTI file |
| `flair_file` | File | FLAIR NIfTI file |

Optional files:

| Field | Type | Description |
| --- | --- | --- |
| `seg_file` | File | Segmentation mask NIfTI. Used for better classification/grading slice selection. |

Optional form fields:

| Field | Type | Description |
| --- | --- | --- |
| `patient_id` | string | Patient/case identifier |
| `tta_rounds` | number | Accepted but ignored. API always uses `1`. |
| `slice_numbers` | string | Comma-separated slice indices for segmentation only. |

### JavaScript FormData Example

```ts
async function fullDiagnosis(params: {
  apiBaseUrl: string;
  t1File: File;
  t1ceFile: File;
  t2File: File;
  flairFile: File;
  segFile?: File;
  patientId?: string;
  sliceNumbers?: number[];
}) {
  const formData = new FormData();
  formData.append("t1_file", params.t1File);
  formData.append("t1ce_file", params.t1ceFile);
  formData.append("t2_file", params.t2File);
  formData.append("flair_file", params.flairFile);

  if (params.segFile) formData.append("seg_file", params.segFile);
  if (params.patientId) formData.append("patient_id", params.patientId);
  if (params.sliceNumbers?.length) {
    formData.append("slice_numbers", params.sliceNumbers.join(","));
  }

  formData.append("tta_rounds", "1");

  const response = await fetch(`${params.apiBaseUrl}/predict/full`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail ?? "Full diagnosis failed");
  }

  return response.json();
}
```

### Example cURL

```bash
curl -X POST "http://127.0.0.1:8002/predict/full" \
  -F "t1_file=@/path/brain_t1.nii.gz" \
  -F "t1ce_file=@/path/brain_t1ce.nii.gz" \
  -F "t2_file=@/path/brain_t2.nii.gz" \
  -F "flair_file=@/path/brain_flair.nii.gz" \
  -F "patient_id=BT0001" \
  -F "slice_numbers=60,65,70,75,80"
```

### Response

The response combines the previous three result objects.

```json
{
  "request_id": "0f530ea7-a5db-4fe2-9810-9b3db973b66f",
  "patient_id": "BT0001",
  "classification": {
    "request_id": "8c75ab4c-3cb2-42d5-8d68-d4c531772917",
    "patient_id": "BT0001",
    "predicted_class": "GLIOBLASTOMA",
    "confidence": 91.2,
    "class_probabilities": {
      "ASTROCYTOMA": 1.1,
      "GLIOBLASTOMA": 91.2,
      "OLIGOASTROCYTOMA": 3.4,
      "OLIGODENDROGLIOMA": 4.3
    },
    "slice_predictions": [],
    "processing_time_seconds": 1.234,
    "tta_rounds_used": 1
  },
  "grading": {
    "request_id": "a17b87f9-6f58-4b0a-b545-dbf5890355fa",
    "patient_id": "BT0001",
    "predicted_class": "Grade IV",
    "confidence": 89.7,
    "class_probabilities": {
      "Grade II": 2.1,
      "Grade III": 8.2,
      "Grade IV": 89.7
    },
    "slice_predictions": [],
    "processing_time_seconds": 1.456,
    "tta_rounds_used": 1
  },
  "segmentation": {
    "request_id": "9c163ddd-4970-42af-8992-d42570dbdf89",
    "patient_id": "BT0001",
    "mask_png_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
    "nifti_segmentation_base64": "H4sIAAAAAAAC...",
    "original_shape": [240, 240, 155],
    "segmented_slices": [60, 65, 70, 75, 80],
    "region_stats": {
      "NOT tumor": {
        "pixel_count": 8800000,
        "percentage": 98.55
      },
      "NECROTIC/CORE": {
        "pixel_count": 32000,
        "percentage": 0.36
      },
      "EDEMA": {
        "pixel_count": 68000,
        "percentage": 0.76
      },
      "ENHANCING": {
        "pixel_count": 29000,
        "percentage": 0.33
      }
    },
    "processing_time_seconds": 2.321,
    "num_slices_segmented": 5
  },
  "processing_time_seconds": 5.432
}
```

---

## TypeScript Types

Use these types in the frontend API layer.

```ts
export type TumorClass =
  | "ASTROCYTOMA"
  | "GLIOBLASTOMA"
  | "OLIGOASTROCYTOMA"
  | "OLIGODENDROGLIOMA";

export type TumorGrade = "Grade II" | "Grade III" | "Grade IV";

export type SegmentationClass =
  | "NOT tumor"
  | "NECROTIC/CORE"
  | "EDEMA"
  | "ENHANCING";

export interface SlicePrediction {
  slice_number: number;
  z_index: number;
  predicted_class: string;
  confidence: number;
  class_probabilities: Record<string, number>;
}

export interface ClassificationResult {
  request_id: string;
  patient_id: string | null;
  predicted_class: TumorClass;
  confidence: number;
  class_probabilities: Record<TumorClass, number>;
  slice_predictions: SlicePrediction[];
  processing_time_seconds: number;
  tta_rounds_used: number;
}

export interface GradingResult {
  request_id: string;
  patient_id: string | null;
  predicted_class: TumorGrade;
  confidence: number;
  class_probabilities: Record<TumorGrade, number>;
  slice_predictions: SlicePrediction[];
  processing_time_seconds: number;
  tta_rounds_used: number;
}

export interface SegmentationRegionStat {
  pixel_count: number;
  percentage: number;
}

export interface SegmentationResult {
  request_id: string;
  patient_id: string | null;
  mask_png_base64: string;
  nifti_segmentation_base64: string;
  original_shape: [number, number, number];
  segmented_slices: number[];
  region_stats: Record<SegmentationClass, SegmentationRegionStat>;
  processing_time_seconds: number;
  num_slices_segmented: number;
}

export interface FullDiagnosticResult {
  request_id: string;
  patient_id: string | null;
  classification: ClassificationResult;
  grading: GradingResult;
  segmentation: SegmentationResult;
  processing_time_seconds: number;
}
```

---

## Recommended Frontend Integration Pattern

Create a small API client file, for example:

```text
src/api/brainTumorApi.ts
```

Recommended functions:

```text
getHealth()
getModelStatus()
classifyTumor()
gradeTumor()
segmentTumor()
fullDiagnosis()
```

Frontend UI should:

1. Call `/models/status` before showing inference actions.
2. Require the correct file fields before submitting.
3. Show a loading state during inference.
4. Handle `503` as "model not loaded".
5. Use `mask_png_base64` as an image preview.
6. Treat `nifti_segmentation_base64` as a downloadable result, not as display text.

---

## Endpoint Summary

| Method | Path | Purpose | Body Type |
| --- | --- | --- | --- |
| `GET` | `/health` | Server liveness | None |
| `GET` | `/models/status` | Loaded model status | None |
| `POST` | `/predict/classify` | Tumor type classification | `multipart/form-data` |
| `POST` | `/predict/grade` | Tumor grade prediction | `multipart/form-data` |
| `POST` | `/predict/segment` | Tumor segmentation | `multipart/form-data` |
| `POST` | `/predict/full` | Classification + grading + segmentation | `multipart/form-data` |
