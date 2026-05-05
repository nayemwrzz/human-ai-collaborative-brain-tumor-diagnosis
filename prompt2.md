You are working on an existing thesis project:

Human–AI Collaborative Brain Tumor MRI Diagnosis Platform.

The platform supports:
- MRI case management
- NIfTI file storage
- expert manual segmentation
- AI-assisted expert segmentation later
- tumor classification
- WHO-oriented tumor grading
- performance metric calculation

Current goal:
Set up the full local database and storage foundation using:
- PostgreSQL for structured data
- MinIO for .nii/.nii.gz files and segmentation masks
- FastAPI backend integration
- SQLAlchemy ORM
- Alembic migrations
- Docker Compose

Important:
MinIO is not a relational database. It is S3-compatible object storage. PostgreSQL must store only metadata and object keys. Large files must be stored in MinIO.

Do not store .nii.gz files directly inside PostgreSQL.

====================================================
TECH STACK
====================================================

Backend:
- FastAPI
- Python
- SQLAlchemy 2.x style
- Alembic
- Pydantic
- PostgreSQL
- MinIO Python SDK
- Docker Compose

Local infrastructure:
- PostgreSQL container
- MinIO container
- Redis container optional, but include it because background jobs may be added later
- Backend container optional, but local non-container backend should also work

====================================================
REQUIRED DELIVERABLES
====================================================

Create or update the backend so that it includes:

1. docker-compose.yml
2. .env.example
3. PostgreSQL connection setup
4. SQLAlchemy database session setup
5. Alembic migration setup
6. Full ORM models for the platform
7. Initial Alembic migration
8. Seed script for lookup tables and demo data
9. MinIO client setup
10. Storage service for upload/download/presigned URLs
11. Repository/service layer replacing mock data
12. API routes connected to PostgreSQL and MinIO
13. Clear README instructions for running locally

====================================================
LOCAL DOCKER COMPOSE REQUIREMENTS
====================================================

Create docker-compose.yml with:

Services:
- postgres
- minio
- redis

PostgreSQL:
- image: postgres:16 or latest stable PostgreSQL image
- container name: brain_tumor_postgres
- expose local port 5432
- use named volume postgres_data
- read environment variables from .env

Required PostgreSQL env:
- POSTGRES_DB
- POSTGRES_USER
- POSTGRES_PASSWORD

MinIO:
- image: quay.io/minio/minio:latest
- container name: brain_tumor_minio
- command: server /data --console-address ":9001"
- expose ports:
  - 9000 for S3 API
  - 9001 for MinIO console
- use named volume minio_data
- read environment variables from .env

Required MinIO env:
- MINIO_ROOT_USER
- MINIO_ROOT_PASSWORD

Redis:
- image: redis:7
- port 6379
- named volume optional

Add healthchecks where practical.

Example local ports:
- PostgreSQL: localhost:5432
- MinIO API: localhost:9000
- MinIO Console: localhost:9001
- Redis: localhost:6379

====================================================
ENVIRONMENT VARIABLES
====================================================

Create .env.example with:

DATABASE_URL=postgresql+psycopg://brain_tumor_user:brain_tumor_password@localhost:5432/brain_tumor_db

POSTGRES_DB=brain_tumor_db
POSTGRES_USER=brain_tumor_user
POSTGRES_PASSWORD=brain_tumor_password

MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin123
MINIO_BUCKET_NAME=brain-tumor-platform
MINIO_SECURE=false

REDIS_URL=redis://localhost:6379/0

JWT_SECRET_KEY=change_this_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

APP_ENV=development

Important:
Use strong secrets in real deployment, but development defaults are okay for local setup.

====================================================
BACKEND PROJECT STRUCTURE
====================================================

Use this structure or adapt cleanly:

backend/
  app/
    main.py

    core/
      config.py
      database.py
      security.py

    db/
      base.py
      session.py
      seed.py

    models/
      user.py
      lookup.py
      study.py
      case.py
      storage.py
      ai.py
      assignment.py
      annotation.py
      segmentation.py
      diagnostic.py
      metrics.py
      audit.py

    schemas/
      auth.py
      user.py
      case.py
      assignment.py
      annotation.py
      storage.py
      metrics.py

    repositories/
      user_repository.py
      case_repository.py
      assignment_repository.py
      storage_repository.py
      segmentation_repository.py
      diagnostic_repository.py
      metrics_repository.py

    services/
      auth_service.py
      storage_service.py
      minio_service.py
      case_service.py
      assignment_service.py
      annotation_service.py
      metrics_service.py

    api/
      routes/
        auth.py
        users.py
        cases.py
        expert_assignments.py
        annotation.py
        files.py
        metrics.py
        admin.py

  alembic/
    versions/

  alembic.ini
  requirements.txt
  docker-compose.yml
  .env.example
  README.md

====================================================
DATABASE DESIGN PRINCIPLES
====================================================

Use UUID primary keys for main transactional tables.

Use small integer IDs for lookup tables.

Use timezone-aware timestamps:
- created_at
- updated_at
- deleted_at where useful

Use soft deletes where appropriate:
- users.deleted_at
- cases.deleted_at
- storage_objects.is_deleted

Use foreign keys.

Use indexes on:
- user_id
- case_id
- assignment_id
- study_arm
- status
- created_at
- object_key
- modality

Use JSONB fields for flexible metadata:
- metadata_json
- request_payload_json
- response_payload_json
- probabilities_json
- label_schema_json

Do not use PostgreSQL ENUM types. Use lookup tables instead so values can be extended later.

====================================================
DATABASE TABLES TO IMPLEMENT
====================================================

Implement the following tables as SQLAlchemy ORM models and Alembic migration.

Use exact or very close table names.

----------------------------------------------------
1. roles
----------------------------------------------------

Purpose:
Stores user role types.

Fields:
- id: small integer primary key
- code: unique string
- name: string
- description: text nullable
- created_at

Seed values:
- ADMIN
- EXPERT
- AI_POWERED_EXPERT
- RESEARCHER
- REVIEWER
- VIEWER

Important:
For the current app, only ADMIN, EXPERT, and AI_POWERED_EXPERT are required in UI, but keep the others for future expansion.

----------------------------------------------------
2. user_statuses
----------------------------------------------------

Fields:
- id
- code unique
- name

Seed values:
- ACTIVE
- DISABLED
- PENDING
- LOCKED

----------------------------------------------------
3. users
----------------------------------------------------

Fields:
- id UUID primary key
- email unique, case-insensitive if possible
- password_hash
- full_name
- role_id FK roles.id
- status_id FK user_statuses.id
- institution nullable
- department nullable
- designation nullable
- medical_license_no nullable
- years_of_experience nullable
- specialization nullable
- timezone default Asia/Dhaka
- last_login_at nullable
- failed_login_attempts default 0
- locked_until nullable
- created_at
- updated_at
- deleted_at nullable

Indexes:
- email
- role_id
- status_id
- deleted_at

----------------------------------------------------
4. case_statuses
----------------------------------------------------

Seed values:
- DRAFT
- READY
- ASSIGNED
- IN_PROGRESS
- SUBMITTED
- COMPLETED
- EXCLUDED
- ARCHIVED

----------------------------------------------------
5. study_arms
----------------------------------------------------

Seed values:
- MANUAL_ONLY
- AI_ASSISTED
- AI_ONLY
- REVIEW_GT

Fields:
- id
- code unique
- name
- ai_visible boolean
- description

Important:
MANUAL_ONLY must have ai_visible=false.
AI_ASSISTED must have ai_visible=true.

----------------------------------------------------
6. modality_types
----------------------------------------------------

Seed values:
- FLAIR
- T1CE
- T1
- T2
- SEG_GT
- SEG_AI
- SEG_HUMAN
- OTHER

Current app requires FLAIR and T1CE only, but keep T1 and T2 for future.

----------------------------------------------------
7. tumor_types
----------------------------------------------------

Seed values:
- GLIOMA
- MENINGIOMA
- PITUITARY
- OTHER

Fields:
- id
- code unique
- name
- parent_id nullable FK tumor_types.id
- is_active boolean default true
- description nullable

Important:
Make these configurable from DB, not hardcoded permanently in frontend.

----------------------------------------------------
8. who_grades
----------------------------------------------------

Seed values:
- GRADE_2
- GRADE_3
- GRADE_4
- UNKNOWN

Fields:
- id
- code unique
- name
- numeric_grade nullable
- description nullable

Important:
Frontend should show Grade 2, Grade 3, Grade 4 for the current project.

----------------------------------------------------
9. assignment_statuses
----------------------------------------------------

Seed values:
- ASSIGNED
- IN_PROGRESS
- SUBMITTED
- APPROVED
- REJECTED
- CANCELLED

----------------------------------------------------
10. segmentation_source_types
----------------------------------------------------

Seed values:
- HUMAN_MANUAL
- HUMAN_EDITED_AI
- AI_INITIAL
- IMPORTED_GT
- CONSENSUS_GT
- AUTOSAVE

----------------------------------------------------
11. storage_buckets
----------------------------------------------------

Purpose:
Tracks MinIO/S3 buckets.

Fields:
- id small integer primary key
- bucket_name unique
- provider default MINIO
- region nullable
- base_url nullable
- is_active boolean default true
- created_at

Seed:
- bucket_name from MINIO_BUCKET_NAME

----------------------------------------------------
12. storage_objects
----------------------------------------------------

Purpose:
Stores metadata for every file in MinIO.

Fields:
- id UUID primary key
- bucket_id FK storage_buckets.id
- object_key text not null
- original_filename text nullable
- content_type string nullable
- file_extension string nullable
- file_size_bytes bigint nullable
- checksum_sha256 char(64) nullable
- is_encrypted boolean default false
- is_deleted boolean default false
- created_by FK users.id nullable
- created_at
- deleted_at nullable
- metadata_json JSONB default {}

Constraints:
- unique(bucket_id, object_key)
- file_size_bytes >= 0

Indexes:
- bucket_id, object_key
- created_by
- is_deleted

Important:
This table stores references only. Actual file is stored in MinIO.

----------------------------------------------------
13. cases
----------------------------------------------------

Purpose:
One row per MRI case.

Fields:
- id UUID primary key
- case_code unique
- patient_anonymized_id nullable
- dataset_source nullable
- external_dataset_case_id nullable
- status_id FK case_statuses.id
- ground_truth_tumor_type_id FK tumor_types.id nullable
- ground_truth_grade_id FK who_grades.id nullable
- notes nullable
- exclusion_reason nullable
- created_by FK users.id nullable
- created_at
- updated_at
- deleted_at nullable
- metadata_json JSONB default {}

Indexes:
- case_code
- status_id
- ground_truth_tumor_type_id
- ground_truth_grade_id

Important:
Never store real patient names or real hospital IDs.

----------------------------------------------------
14. case_files
----------------------------------------------------

Purpose:
Connects cases to MRI files stored in MinIO.

Fields:
- id UUID primary key
- case_id FK cases.id
- modality_type_id FK modality_types.id
- storage_object_id FK storage_objects.id
- file_role string default INPUT
- is_primary boolean default false
- is_registered boolean default false
- is_brain_extracted boolean default false
- image_shape_x nullable int
- image_shape_y nullable int
- image_shape_z nullable int
- voxel_spacing_x nullable numeric
- voxel_spacing_y nullable numeric
- voxel_spacing_z nullable numeric
- orientation nullable string
- created_at
- metadata_json JSONB default {}

Constraints:
- unique(case_id, modality_type_id, storage_object_id)

Indexes:
- case_id
- modality_type_id
- storage_object_id

----------------------------------------------------
15. ai_models
----------------------------------------------------

Purpose:
Model registry for segmentation/classification/grading models.

Fields:
- id UUID primary key
- model_name
- model_version
- task_type string or FK lookup
- architecture nullable
- framework nullable
- training_dataset nullable
- input_modalities_json JSONB default []
- config_json JSONB default {}
- metrics_json JSONB default {}
- is_active boolean default true
- created_at

Unique:
- model_name + model_version + task_type

----------------------------------------------------
16. ai_runs
----------------------------------------------------

Purpose:
Stores AI inference runs.

Fields:
- id UUID primary key
- case_id FK cases.id
- requested_by FK users.id nullable
- segmentation_model_id FK ai_models.id nullable
- classification_model_id FK ai_models.id nullable
- grading_model_id FK ai_models.id nullable
- status string default PENDING
- request_payload_json JSONB default {}
- response_payload_json JSONB default {}
- started_at nullable
- completed_at nullable
- total_processing_time_seconds nullable numeric
- error_message nullable
- created_at

Indexes:
- case_id
- status
- created_at

----------------------------------------------------
17. ai_segmentation_outputs
----------------------------------------------------

Fields:
- id UUID primary key
- ai_run_id FK ai_runs.id
- case_id FK cases.id
- storage_object_id FK storage_objects.id
- label_schema_json JSONB default {}
- tumor_volume_ml nullable numeric
- confidence_score nullable numeric
- created_at
- metadata_json JSONB default {}

----------------------------------------------------
18. ai_diagnostic_outputs
----------------------------------------------------

Fields:
- id UUID primary key
- ai_run_id FK ai_runs.id
- case_id FK cases.id
- predicted_tumor_type_id FK tumor_types.id nullable
- tumor_type_confidence nullable numeric
- tumor_type_probabilities_json JSONB default {}
- predicted_grade_id FK who_grades.id nullable
- grade_confidence nullable numeric
- grade_probabilities_json JSONB default {}
- raw_output_json JSONB default {}
- created_at

----------------------------------------------------
19. assignments
----------------------------------------------------

Purpose:
Which expert works on which case under which study arm.

Fields:
- id UUID primary key
- case_id FK cases.id
- user_id FK users.id
- study_arm_id FK study_arms.id
- status_id FK assignment_statuses.id
- ai_run_id FK ai_runs.id nullable
- assigned_by FK users.id nullable
- assignment_batch_code nullable
- case_order_index nullable integer
- blinded_to_ai boolean default true
- blinded_to_ground_truth boolean default true
- due_at nullable
- assigned_at default now
- started_at nullable
- submitted_at nullable
- approved_at nullable
- cancelled_at nullable
- cancellation_reason nullable
- created_at
- updated_at
- metadata_json JSONB default {}

Indexes:
- case_id
- user_id
- study_arm_id
- status_id
- ai_run_id

Important:
Manual expert assignments must not expose AI data.
AI-powered expert assignments may expose AI data later.

Constraint:
Prevent duplicate active assignment for same user + case + study_arm where cancelled_at is null.

----------------------------------------------------
20. annotation_sessions
----------------------------------------------------

Purpose:
Tracks time spent per annotation session.

Fields:
- id UUID primary key
- assignment_id FK assignments.id
- case_id FK cases.id
- user_id FK users.id
- session_number integer default 1
- status string default ACTIVE
- started_at
- ended_at nullable
- total_elapsed_seconds nullable numeric
- total_active_seconds nullable numeric
- total_idle_seconds nullable numeric
- idle_threshold_seconds default 120
- browser_name nullable
- os_name nullable
- device_type nullable
- ip_address nullable
- user_agent nullable
- created_at
- metadata_json JSONB default {}

Unique:
- assignment_id + session_number

----------------------------------------------------
21. interaction_events
----------------------------------------------------

Purpose:
Stores editing/tool events.

Fields:
- id UUID primary key
- session_id FK annotation_sessions.id
- assignment_id FK assignments.id
- case_id FK cases.id
- user_id FK users.id
- event_type string
- event_timestamp default now
- tool_name nullable
- modality_type_id FK modality_types.id nullable
- orientation nullable
- slice_index nullable integer
- brush_size nullable numeric
- label_value nullable integer
- duration_ms nullable integer
- metadata_json JSONB default {}

Indexes:
- session_id
- assignment_id
- case_id
- user_id
- event_type
- event_timestamp

----------------------------------------------------
22. segmentation_versions
----------------------------------------------------

Purpose:
Stores every segmentation mask version.

Fields:
- id UUID primary key
- assignment_id FK assignments.id nullable
- session_id FK annotation_sessions.id nullable
- case_id FK cases.id
- user_id FK users.id nullable
- ai_run_id FK ai_runs.id nullable
- source_type_id FK segmentation_source_types.id
- parent_segmentation_id FK segmentation_versions.id nullable
- storage_object_id FK storage_objects.id
- version_number integer default 1
- label_schema_json JSONB default {}
- is_final boolean default false
- is_reference boolean default false
- is_active_reference boolean default false
- is_approved boolean default false
- approved_by FK users.id nullable
- approved_at nullable
- tumor_volume_ml nullable numeric
- edit_count integer default 0
- save_reason nullable string
- created_at
- metadata_json JSONB default {}

Constraints:
- version_number > 0
- edit_count >= 0
- only one final segmentation per assignment
- only one active reference segmentation per case

Important:
For manual expert:
source_type = HUMAN_MANUAL

For AI-powered expert later:
source_type = HUMAN_EDITED_AI
parent_segmentation_id should point to AI_INITIAL segmentation.

For ground truth:
source_type = IMPORTED_GT or CONSENSUS_GT
is_reference = true
is_active_reference = true

----------------------------------------------------
23. diagnostic_reviews
----------------------------------------------------

Purpose:
Stores expert tumor classification and grade answers.

Fields:
- id UUID primary key
- assignment_id FK assignments.id
- case_id FK cases.id
- user_id FK users.id
- ai_run_id FK ai_runs.id nullable
- ai_predicted_tumor_type_id FK tumor_types.id nullable
- ai_tumor_type_confidence nullable numeric
- ai_predicted_grade_id FK who_grades.id nullable
- ai_grade_confidence nullable numeric
- expert_final_tumor_type_id FK tumor_types.id
- expert_final_grade_id FK who_grades.id
- expert_agreed_with_ai_classification nullable boolean
- expert_agreed_with_ai_grade nullable boolean
- classification_review_time_seconds nullable numeric
- grading_review_time_seconds nullable numeric
- confidence_by_expert nullable numeric
- notes nullable
- is_final boolean default true
- created_at
- updated_at
- metadata_json JSONB default {}

Constraints:
- only one final diagnostic review per assignment

Important:
For normal EXPERT users, AI fields should be null or not exposed.

----------------------------------------------------
24. segmentation_metrics
----------------------------------------------------

Purpose:
Segmentation performance metrics.

Fields:
- id UUID primary key
- case_id FK cases.id
- assignment_id FK assignments.id nullable
- user_id FK users.id nullable
- study_arm_id FK study_arms.id nullable
- predicted_segmentation_id FK segmentation_versions.id
- reference_segmentation_id FK segmentation_versions.id
- label_value nullable integer
- label_name nullable string
- dice_score nullable numeric
- iou_score nullable numeric
- hausdorff_95_mm nullable numeric
- assd_mm nullable numeric
- sensitivity nullable numeric
- specificity nullable numeric
- precision_score nullable numeric
- recall_score nullable numeric
- f1_score nullable numeric
- volume_predicted_ml nullable numeric
- volume_reference_ml nullable numeric
- volume_difference_ml nullable numeric
- volume_difference_percent nullable numeric
- false_positive_voxels nullable bigint
- false_negative_voxels nullable bigint
- true_positive_voxels nullable bigint
- true_negative_voxels nullable bigint
- calculated_at
- calculation_version nullable string
- metadata_json JSONB default {}

Important:
For now, metric calculations may be stubbed if actual NIfTI processing is not ready, but keep schema correct.

----------------------------------------------------
25. diagnostic_metrics
----------------------------------------------------

Purpose:
Classification and grading correctness.

Fields:
- id UUID primary key
- case_id FK cases.id
- assignment_id FK assignments.id nullable
- user_id FK users.id nullable
- study_arm_id FK study_arms.id nullable
- diagnostic_review_id FK diagnostic_reviews.id nullable
- ai_run_id FK ai_runs.id nullable
- predicted_tumor_type_id FK tumor_types.id nullable
- reference_tumor_type_id FK tumor_types.id nullable
- classification_correct boolean nullable
- predicted_grade_id FK who_grades.id nullable
- reference_grade_id FK who_grades.id nullable
- grading_correct boolean nullable
- grade_absolute_error nullable integer
- ai_human_classification_agreement nullable boolean
- ai_human_grade_agreement nullable boolean
- calculated_at
- calculation_version nullable string
- metadata_json JSONB default {}

----------------------------------------------------
26. time_efficiency_metrics
----------------------------------------------------

Purpose:
Tracks time and interaction summary.

Fields:
- id UUID primary key
- case_id FK cases.id
- assignment_id FK assignments.id
- user_id FK users.id
- study_arm_id FK study_arms.id
- total_elapsed_seconds nullable numeric
- total_active_seconds nullable numeric
- total_idle_seconds nullable numeric
- segmentation_editing_seconds nullable numeric
- classification_review_seconds nullable numeric
- grading_review_seconds nullable numeric
- total_interaction_events nullable integer
- brush_draw_count nullable integer
- erase_count nullable integer
- undo_count nullable integer
- redo_count nullable integer
- save_count nullable integer
- autosave_count nullable integer
- segmentation_versions_count nullable integer
- calculated_at
- metadata_json JSONB default {}

----------------------------------------------------
27. experiment_results
----------------------------------------------------

Purpose:
Convenient final result table for dashboard/export.

Fields:
- id UUID primary key
- case_id FK cases.id
- assignment_id FK assignments.id nullable
- user_id FK users.id nullable
- study_arm_id FK study_arms.id
- ai_run_id FK ai_runs.id nullable
- final_segmentation_id FK segmentation_versions.id nullable
- diagnostic_review_id FK diagnostic_reviews.id nullable
- segmentation_metric_id FK segmentation_metrics.id nullable
- diagnostic_metric_id FK diagnostic_metrics.id nullable
- time_metric_id FK time_efficiency_metrics.id nullable
- is_included_in_analysis boolean default true
- exclusion_reason nullable
- created_at
- updated_at
- metadata_json JSONB default {}

----------------------------------------------------
28. audit_logs
----------------------------------------------------

Purpose:
Track important system actions.

Fields:
- id UUID primary key
- actor_user_id FK users.id nullable
- action string
- entity_type string
- entity_id UUID nullable
- case_id FK cases.id nullable
- assignment_id FK assignments.id nullable
- ip_address nullable
- user_agent nullable
- before_json JSONB nullable
- after_json JSONB nullable
- metadata_json JSONB default {}
- created_at

Actions to log:
- USER_LOGIN
- CASE_CREATED
- CASE_FILE_UPLOADED
- ASSIGNMENT_CREATED
- ANNOTATION_STARTED
- SEGMENTATION_DRAFT_SAVED
- SEGMENTATION_SUBMITTED
- DIAGNOSTIC_REVIEW_SUBMITTED
- METRICS_CALCULATED
- FILE_DOWNLOAD_URL_CREATED

====================================================
MINIO STORAGE DESIGN
====================================================

Use one bucket:
brain-tumor-platform

Object key format:

Case modalities:
cases/{case_code}/modalities/flair.nii.gz
cases/{case_code}/modalities/t1ce.nii.gz

Ground truth:
cases/{case_code}/ground_truth/segmentation.nii.gz

Expert annotation drafts:
cases/{case_code}/annotations/{assignment_id}/drafts/draft_{version_number}.nii.gz

Expert final segmentation:
cases/{case_code}/annotations/{assignment_id}/final/final_segmentation.nii.gz

AI output later:
cases/{case_code}/ai/{ai_run_id}/segmentation.nii.gz
cases/{case_code}/ai/{ai_run_id}/result.json

Exports later:
exports/{timestamp}/study_results.csv

====================================================
MINIO SERVICE REQUIREMENTS
====================================================

Create a MinIO service with methods:

- get_client()
- ensure_bucket_exists()
- upload_file(
    file_data,
    object_key,
    content_type,
    original_filename,
    created_by_user_id
  )

- upload_uploadfile(
    upload_file: FastAPI UploadFile,
    object_key: str,
    created_by_user_id: UUID | None
  )

- get_presigned_download_url(object_key, expires_minutes=60)
- get_presigned_upload_url(object_key, expires_minutes=60)
- object_exists(object_key)
- delete_object(object_key)
- soft_delete_storage_object(storage_object_id)

Important:
When uploading a file:
1. Upload actual file to MinIO.
2. Create row in storage_objects.
3. Return storage_object record.

Do not create storage_objects row if MinIO upload fails.

Do not upload to MinIO if permission check fails.

====================================================
REQUIRED API ROUTES
====================================================

Update existing mock routes so they use PostgreSQL and MinIO.

----------------------------------------------------
Auth
----------------------------------------------------

POST /auth/login
GET /auth/me

Use database users.
Hash passwords securely.
Seed demo users.

Demo users:
1. admin@example.com / password123 / ADMIN
2. expert@example.com / password123 / EXPERT
3. ai-expert@example.com / password123 / AI_POWERED_EXPERT

----------------------------------------------------
Lookups
----------------------------------------------------

GET /lookups/tumor-types
GET /lookups/who-grades
GET /lookups/modalities

These should read from DB.

----------------------------------------------------
Expert assignments
----------------------------------------------------

GET /expert/assignments

Return assignments for logged-in expert only.

GET /expert/assignments/{assignment_id}

Return assignment details only if:
- assignment belongs to logged-in user
OR user is ADMIN/RESEARCHER.

For EXPERT role:
Do not include AI segmentation, AI classification, AI grade, or AI confidence.

For AI_POWERED_EXPERT:
The schema can support AI fields later, but if not implemented yet, return null.

----------------------------------------------------
Files
----------------------------------------------------

GET /files/{storage_object_id}/download-url

Requirements:
- Check user permission before returning URL.
- Expert can only access files for assigned cases.
- Do not allow random access to arbitrary file IDs.
- Return presigned MinIO URL.

Response:
{
  "storage_object_id": "...",
  "download_url": "...",
  "expires_in_seconds": 3600
}

----------------------------------------------------
Admin case upload
----------------------------------------------------

POST /admin/cases

Create case metadata.

POST /admin/cases/{case_id}/files

Upload case files:
- modality: FLAIR or T1CE or SEG_GT
- file: UploadFile

Flow:
1. Check admin permission.
2. Build object key.
3. Upload file to MinIO.
4. Create storage_objects row.
5. Create case_files row.
6. Return case file data.

For SEG_GT:
Also create a segmentation_versions row:
- source_type = IMPORTED_GT
- is_reference = true
- is_active_reference = true

----------------------------------------------------
Admin assignments
----------------------------------------------------

POST /admin/assignments

Create assignment:
- case_id
- user_id
- study_arm: MANUAL_ONLY or AI_ASSISTED
- optional ai_run_id

Rules:
- EXPERT should normally receive MANUAL_ONLY.
- AI_POWERED_EXPERT should normally receive AI_ASSISTED.
- Manual-only assignments must have blinded_to_ai=true.
- Ground truth must always be hidden from experts.

----------------------------------------------------
Annotation
----------------------------------------------------

POST /expert/assignments/{assignment_id}/start

Flow:
1. Check assignment belongs to logged-in user.
2. Mark assignment IN_PROGRESS if needed.
3. Create annotation_sessions row.
4. Return session_id.

POST /expert/assignments/{assignment_id}/save-draft

Request:
- segmentation file UploadFile
- session_id
- interaction counts optional
- notes optional

Flow:
1. Check assignment belongs to logged-in user.
2. Upload draft segmentation to MinIO.
3. Create storage_objects row.
4. Create segmentation_versions row:
   - source_type = AUTOSAVE or HUMAN_MANUAL
   - is_final = false
5. Increment version_number.

POST /expert/assignments/{assignment_id}/submit

Request should support multipart form:
- final segmentation file UploadFile
- session_id
- selected_tumor_type_id
- selected_who_grade_id
- notes
- started_at
- submitted_at
- total_time_seconds
- brush_draw_count
- erase_count
- undo_count
- redo_count
- save_count

Flow:
1. Check assignment belongs to logged-in user.
2. Validate tumor type exists.
3. Validate WHO grade exists.
4. Upload final segmentation to MinIO.
5. Create storage_objects row.
6. Create segmentation_versions row:
   - source_type = HUMAN_MANUAL for EXPERT
   - source_type = HUMAN_EDITED_AI for AI_POWERED_EXPERT later
   - is_final = true
7. Create diagnostic_reviews row.
8. Mark assignment SUBMITTED.
9. Create/update annotation_sessions ended_at.
10. Calculate basic metric records if ground truth exists.
11. Return submission result.

----------------------------------------------------
Metrics
----------------------------------------------------

POST /metrics/calculate/{assignment_id}

Calculate and save:
- segmentation_metrics
- diagnostic_metrics
- time_efficiency_metrics
- experiment_results

For now, if real NIfTI mask calculation is not implemented, create clean stub functions with TODO comments and return mock numeric values only in development mode.

But classification and grade correctness should be real:
- Compare expert_final_tumor_type_id with cases.ground_truth_tumor_type_id
- Compare expert_final_grade_id with cases.ground_truth_grade_id
- grade_absolute_error = abs(expert_grade.numeric_grade - ground_truth_grade.numeric_grade)

GET /metrics/expert-summary/{user_id}

Return:
- total submitted assignments
- average Dice if available
- classification accuracy
- grade accuracy
- average total time
- average brush/erase counts

====================================================
PERMISSION AND SECURITY RULES
====================================================

This is critical.

1. Normal EXPERT must never receive:
- AI segmentation
- AI classification
- AI grade
- AI probabilities
- AI confidence
- ground-truth segmentation
- ground-truth classification
- ground-truth grade

2. AI_POWERED_EXPERT may receive AI output later, but still must not receive ground truth.

3. Only ADMIN/RESEARCHER can upload cases and assign cases.

4. Expert can access only their own assignments.

5. File download URLs must only be generated after permission checks.

6. Never expose MinIO root credentials to frontend.

7. Frontend only receives temporary presigned URLs.

8. Do not store real patient identifiers.

9. Use anonymized patient IDs only.

====================================================
SEED DATA
====================================================

Create seed script:

Command:
python -m app.db.seed

Seed:
- lookup tables
- MinIO bucket record
- demo admin user
- demo expert user
- demo AI-powered expert user
- optional demo case CASE_001
- optional demo assignment for expert user

Do not require actual .nii.gz files for seed unless sample files exist.

If sample files do not exist, create case metadata only.

Seed script must be idempotent:
Running it multiple times should not duplicate lookup values or users.

====================================================
ALEMBIC REQUIREMENTS
====================================================

Set up Alembic correctly.

Commands should work:

alembic revision --autogenerate -m "initial schema"
alembic upgrade head
alembic downgrade -1

Make sure env.py imports all SQLAlchemy models so autogenerate sees them.

Create initial migration with all tables and indexes.

Do not rely on create_all() for production schema creation.
Use Alembic migrations.

It is okay to use create_all only in test utilities, not normal app startup.

====================================================
DATABASE SESSION REQUIREMENTS
====================================================

Create:
- engine
- SessionLocal
- get_db dependency

Use SQLAlchemy session dependency in FastAPI routes.

Make sure sessions are closed properly.

Use transaction handling:
- commit only after all related operations succeed
- rollback on failure

For file upload + DB insert:
- If MinIO upload succeeds but DB insert fails, try to delete uploaded MinIO object to avoid orphan files.
- If DB insert succeeds but later operation fails, rollback DB transaction.

====================================================
Pydantic SCHEMAS
====================================================

Create request/response schemas for:

- LoginRequest
- LoginResponse
- UserRead
- CaseCreate
- CaseRead
- CaseFileRead
- AssignmentCreate
- AssignmentRead
- AssignmentDetailRead
- AnnotationStartResponse
- AnnotationSubmitResponse
- DiagnosticReviewRead
- StorageObjectRead
- PresignedUrlResponse
- MetricResultRead
- ExpertSummaryRead

Use from_attributes=True for ORM reading.

====================================================
METRIC SERVICE REQUIREMENTS
====================================================

Create metrics_service.py with functions:

- dice_score(pred_mask_path, gt_mask_path)
- iou_score(pred_mask_path, gt_mask_path)
- volume_difference(pred_mask_path, gt_mask_path)
- classification_correct(predicted_tumor_type_id, reference_tumor_type_id)
- grade_correct(predicted_grade_id, reference_grade_id)
- grade_absolute_error(predicted_grade_numeric, reference_grade_numeric)
- calculate_assignment_metrics(db, assignment_id)

For now:
- classification correctness must be implemented.
- grade correctness must be implemented.
- grade absolute error must be implemented.
- Dice/IoU can be stubbed if NIfTI processing is not implemented yet.

Add TODO comment:
TODO: implement real NIfTI metric calculation using nibabel/numpy/scipy.

====================================================
REQUIREMENTS.TXT
====================================================

Include at least:

fastapi
uvicorn[standard]
sqlalchemy
psycopg[binary]
alembic
pydantic
pydantic-settings
python-multipart
python-jose[cryptography]
passlib[bcrypt]
minio
redis
numpy
nibabel

Optional:
scipy

====================================================
README REQUIREMENTS
====================================================

Write clear README section:

1. Copy env:
cp .env.example .env

2. Start infrastructure:
docker compose up -d postgres minio redis

3. Run migrations:
alembic upgrade head

4. Seed database:
python -m app.db.seed

5. Run backend:
uvicorn app.main:app --reload

6. Open MinIO console:
http://localhost:9001

7. Login credentials:
admin@example.com / password123
expert@example.com / password123
ai-expert@example.com / password123

8. API docs:
http://localhost:8000/docs

====================================================
TESTING / VALIDATION
====================================================

Add basic tests or at least validation scripts for:

1. Database connection works.
2. MinIO bucket exists or is created.
3. Seed script creates lookup values.
4. Login works for demo users.
5. Expert can fetch only own assignments.
6. Expert cannot access ground-truth file URL directly.
7. Expert cannot access another expert's assignment.
8. Admin can create case.
9. Admin can upload FLAIR/T1CE/SEG_GT files.
10. Expert can submit annotation.
11. Diagnostic correctness calculation works.

If full pytest setup is too much, create a scripts/healthcheck.py that checks:
- DB connection
- MinIO connection
- bucket exists
- seed users exist

====================================================
IMPORTANT IMPLEMENTATION NOTES
====================================================

- Do not break the existing frontend API contract unless necessary.
- Replace mock repositories gradually but keep the routes working.
- Keep service layer clean.
- Keep object storage access inside storage/minio services.
- Never let frontend talk to MinIO using root credentials.
- Only return presigned URLs.
- Do not put business logic inside route functions.
- Use dependency injection for database session and current user.
- Make all role checks reusable.
- Keep code readable and thesis-project friendly.
- Add comments where future AI integration will connect.

====================================================
FINAL EXPECTED RESULT
====================================================

After implementation, I should be able to:

1. Run:
docker compose up -d

2. Run:
alembic upgrade head

3. Run:
python -m app.db.seed

4. Start FastAPI:
uvicorn app.main:app --reload

5. Log in as expert.

6. Fetch assigned cases from PostgreSQL.

7. Admin can upload FLAIR/T1CE/ground-truth segmentation files.

8. Files are stored in MinIO.

9. File metadata is stored in PostgreSQL.

10. Expert can start annotation.

11. Expert can save draft segmentation.

12. Expert can submit final segmentation + tumor classification + WHO grade.

13. Backend stores submission in PostgreSQL and MinIO.

14. Backend can calculate/store basic metrics.

15. Normal expert never sees AI outputs or ground truth.

Build this carefully and robustly.