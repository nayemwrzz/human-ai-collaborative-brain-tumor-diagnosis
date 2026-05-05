# Backend Local Database And Storage

## 1. Environment

```powershell
copy .env.example .env
```

Development defaults are safe for local work only. Use strong secrets for deployment.

## 2. Start Infrastructure

```powershell
docker compose up -d postgres minio redis
```

Ports:

- PostgreSQL: `localhost:5432`
- MinIO API: `localhost:9000`
- MinIO Console: `http://localhost:9001`
- Redis: `localhost:6379`

## 3. Install Python Dependencies

```powershell
pip install -r requirements.txt
```

## 4. Run Migrations

```powershell
alembic upgrade head
```

Useful migration commands:

```powershell
alembic revision --autogenerate -m "describe change"
alembic downgrade -1
```

## 5. Seed Demo Data

```powershell
python -m app.db.seed
```

Seeded users:

- `admin@example.com` / `password123`
- `expert@example.com` / `password123`
- `ai-expert@example.com` / `password123`

The seed is idempotent and creates lookup values, demo users, a MinIO bucket row, and demo case metadata.

## 6. Validate DB And MinIO

```powershell
python scripts/healthcheck.py
```

This checks:

- Database connection
- Seed users
- MinIO connection
- MinIO bucket existence

## 7. Run API

```powershell
uvicorn app.main:app --reload
```

Open:

```text
http://localhost:8000/docs
```

## Important Storage Rule

PostgreSQL stores metadata and MinIO object keys only. Actual `.nii` and `.nii.gz` files are uploaded to MinIO.

## Current Metric Status

Classification and WHO grade correctness are implemented with database comparisons. Dice, IoU, and volume difference are development stubs until real NIfTI processing is connected with `nibabel`, `numpy`, and `scipy`.

## Admin Workflow

1. Log in as `admin@example.com` / `password123`.
2. Open `http://localhost:5173/admin/cases/new`.
3. Enter dataset name, for example `UTSW-GLIOMA`.
4. Enter patient ID / case code, for example `BT00001`.
5. Select ground-truth tumor type and WHO grade.
6. Upload all `.nii` / `.nii.gz` files for that patient.
7. Select the active ground-truth segmentation if more than one segmentation file is detected.
8. Submit the case.
9. Open the case detail page and assign it to an expert.
10. Log in as `expert@example.com` / `password123` and verify the assigned case appears.

MinIO object keys use this format:

```text
{dataset_name}/{patient_id}/{original_filename}
```

Example:

```text
UTSW-GLIOMA/BT00001/brain_flair.nii.gz
UTSW-GLIOMA/BT00001/brain_t1ce.nii.gz
UTSW-GLIOMA/BT00001/tumorseg_manual_correction.nii.gz
```

Duplicate upload strategies:

- `ERROR`: returns `409 Conflict` if the case already exists.
- `ADD_MISSING_ONLY`: skips files whose object key already exists and uploads only new files.
- `REPLACE_EXISTING`: TODO for a later version because safe replacement needs object versioning or a schema change around the current unique object-key constraint.
