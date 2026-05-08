# MRI Helper

Human-AI Collaborative Brain Tumor MRI Diagnosis Platform thesis project.

The backend uses PostgreSQL for structured metadata and MinIO for `.nii/.nii.gz` files. PostgreSQL stores object keys and metadata only; large imaging files belong in MinIO.

## Backend Setup

```bash
cd backend
copy .env.example .env
pip install -r requirements.txt
docker compose up -d postgres minio redis
alembic upgrade head
python -m app.db.seed
python scripts/healthcheck.py
uvicorn app.main:app --reload
```

API docs:

```text
http://localhost:8000/docs
```

MinIO console:

```text
http://localhost:9001
```

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend:

```text
http://localhost:5173/login
```

During local development, frontend API calls use Vite's `/api` proxy to reach `http://localhost:8000`.

## AI Model Server

The AI-powered expert workflow calls the existing model API in `Model Server/brain_tumor_api`. The main backend does not run model inference itself.

Run the model server separately:

```bash
cd "Model Server"
pip install -r brain_tumor_api/requirements.txt
python -m uvicorn brain_tumor_api.main:app --host 127.0.0.1 --port 8002
```

Configure the main backend with:

```env
AI_API_BASE_URL=http://127.0.0.1:8002
AI_API_TIMEOUT_SECONDS=300
```

The main backend uses port `8000`; keep the model server on `8002` to avoid a port conflict.

## Demo Credentials

- `admin@example.com` / `password123`
- `expert@example.com` / `password123`
- `ai-expert@example.com` / `password123`

## Admin Workflow

1. Log in as `admin@example.com` / `password123`.
2. Go to `/admin/cases/new`.
3. Enter `UTSW-GLIOMA` as the dataset name and `BT00001` as the patient ID.
4. Select the ground-truth tumor type and WHO grade.
5. Upload the patient `.nii` / `.nii.gz` files.
6. Submit, open the case detail page, then assign it to an expert.
7. Log in as `expert@example.com` / `password123` and verify the assigned case appears.

Uploaded files are stored in MinIO under:

```text
{dataset_name}/{patient_id}/{original_filename}
```

Example:

```text
UTSW-GLIOMA/BT00001/brain_flair.nii.gz
```

## Manual Validation

1. Open `http://localhost:8000/health`
2. Open `http://localhost:8000/docs`
3. Login with `POST /auth/login`
4. Authorize Swagger with `Bearer <accessToken>`
5. Test `GET /expert/assignments`
6. Test `GET /lookups/tumor-types`
7. Use admin endpoints to create a case, upload FLAIR/T1CE/SEG_GT files, and create assignments.

## Storage Rule

Do not store NIfTI files in PostgreSQL. Store them in MinIO and keep only `storage_objects.object_key`, metadata, checksum, size, and relationships in PostgreSQL.
