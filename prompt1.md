You are building a medical imaging research platform for a thesis project.

Project goal:
Build a Human–AI Collaborative Brain Tumor MRI Diagnosis Platform. The platform will support expert manual segmentation, AI-assisted segmentation correction, tumor classification, and WHO-oriented tumor grading.

Current milestone:
Build the first working version of the EXPERT USER interface and backend flow. Do not build the full admin system yet. Do not finalize the database schema yet. Keep the code modular so PostgreSQL and a full database schema can be added later.

Tech stack:
Frontend:
- React
- TypeScript
- Vite
- React Router
- Tailwind CSS
- shadcn/ui if available
- NiiVue for viewing .nii / .nii.gz MRI files
- TanStack Query or Axios for API calls

Backend:
- FastAPI
- Python
- Temporary in-memory/mock repository layer for now
- Clean service structure so PostgreSQL can be added later
- File references should be treated as URLs or object keys for now

User roles:
- ADMIN
- EXPERT
- AI_POWERED_EXPERT

Build the EXPERT workflow first.

Required pages:

1. Login page
Route:
/login

Requirements:
- Email/password form
- Mock login is acceptable for now
- On successful login, store auth token/user info locally
- Redirect EXPERT user to /expert/dashboard
- Use clean role-based routing structure

2. Expert Dashboard
Route:
/expert/dashboard

Requirements:
- Show list of MRI scan assignments for the logged-in expert
- Each assignment card/table row should show:
  - assignmentId
  - caseId
  - anonymized patient ID
  - status: ASSIGNED, IN_PROGRESS, SUBMITTED, COMPLETED
  - assigned date
  - available modalities
  - button: Start Segmenting or Continue
- Clicking Start Segmenting redirects to:
  /expert/annotation/:assignmentId

3. Expert Annotation Page
Route:
/expert/annotation/:assignmentId

This is the main page.

Requirements:
- Load assignment details from backend
- Show case information
- Show timer
- Load two NIfTI MRI channels:
  - FLAIR
  - T1CE
- Use NiiVue or create a clearly separated viewer component ready for NiiVue integration
- Show segmentation mask overlay layer
- Provide segmentation tools:
  - Brush
  - Eraser
  - Pen/freehand
  - Undo
  - Redo
  - Clear mask
  - Brush size control
  - Mask opacity control
  - Save draft
  - Submit final
- Track editing events in frontend state:
  - brush usage count
  - erase count
  - undo count
  - redo count
  - save count
- The segmentation drawing implementation can be minimal at first, but the architecture must be ready for real NIfTI mask editing.
- Provide placeholder methods for:
  - loadNiftiVolume()
  - loadSegmentationMask()
  - saveSegmentationDraft()
  - submitSegmentation()

Diagnostic questions:
After/during segmentation, show a diagnostic form with:

A. Tumor classification question:
Options for now:
- Glioma
- Meningioma
- Pituitary
- Other

B. WHO grade question:
Options:
- Grade 2
- Grade 3
- Grade 4

Validation:
- Expert cannot submit unless:
  - segmentation mask exists or at least a draft mask has been created
  - tumor classification is selected
  - tumor grade is selected

Submit payload should include:
- assignmentId
- caseId
- userId
- finalSegmentationFile or segmentation object key placeholder
- selectedTumorClass
- selectedWhoGrade
- startedAt
- submittedAt
- totalTimeSeconds
- interactionCounts:
  - brushDrawCount
  - eraseCount
  - undoCount
  - redoCount
  - saveCount

Backend API endpoints to create:

Auth:
POST /auth/login
GET /auth/me

Expert assignments:
GET /expert/assignments
GET /expert/assignments/{assignment_id}

Annotation:
POST /expert/assignments/{assignment_id}/start
POST /expert/assignments/{assignment_id}/save-draft
POST /expert/assignments/{assignment_id}/submit

Files:
GET /files/{file_id}/download-url

Metrics:
POST /metrics/calculate/{assignment_id}
GET /metrics/expert-summary/{user_id}

For now, these endpoints may use mock data and placeholder logic. But structure them properly using routers, services, and models.

Backend data models for now:
Use Pydantic models for:
- User
- LoginRequest
- LoginResponse
- Assignment
- CaseFile
- AnnotationStartResponse
- AnnotationSubmitRequest
- AnnotationSubmitResponse
- MetricResult
- ExpertSummary

Important:
The normal EXPERT user must NOT receive AI outputs:
- no AI segmentation
- no AI classification
- no AI grade prediction
- no AI confidence scores

The AI_POWERED_EXPERT role will later receive AI outputs, but do not implement the full AI-assisted interface yet. Just keep the code ready for it.

Ground truth:
The project has ground truth:
- ground truth segmentation .nii.gz
- ground truth classification
- ground truth WHO grade

For now, implement metric functions as backend service stubs:
- dice_score(pred_mask, gt_mask)
- iou_score(pred_mask, gt_mask)
- volume_difference(pred_mask, gt_mask)
- classification_correct(predicted_class, gt_class)
- grade_correct(predicted_grade, gt_grade)
- grade_absolute_error(predicted_grade, gt_grade)

If actual NIfTI mask comparison is too much for this first step, create the functions with clear TODOs and mock outputs, but keep the interfaces correct.

Recommended project structure:

frontend/
  src/
    api/
      client.ts
      authApi.ts
      assignmentApi.ts
      annotationApi.ts
      metricsApi.ts
    components/
      layout/
      ui/
      viewer/
        NiftiViewer.tsx
        SegmentationToolbar.tsx
        DiagnosticForm.tsx
    pages/
      LoginPage.tsx
      ExpertDashboardPage.tsx
      ExpertAnnotationPage.tsx
    routes/
      AppRoutes.tsx
      ProtectedRoute.tsx
    stores/
      authStore.ts
      annotationStore.ts
    types/
      auth.ts
      assignment.ts
      annotation.ts
      metrics.ts
    utils/
      time.ts
      validation.ts

backend/
  app/
    main.py
    api/
      routes/
        auth.py
        expert_assignments.py
        annotation.py
        files.py
        metrics.py
    core/
      config.py
      security.py
    models/
      schemas.py
    services/
      auth_service.py
      assignment_service.py
      annotation_service.py
      file_service.py
      metrics_service.py
    repositories/
      mock_repository.py

Frontend design:
- Clean medical/research dashboard look
- Left panel for tools/modalities
- Main center area for MRI viewer
- Right panel for diagnostic form and case information
- Top bar with timer, save draft, submit button
- Responsive enough for desktop/laptop use

Annotation page layout:
Top:
- case ID
- timer
- save draft
- submit

Left:
- modality selector: FLAIR, T1CE
- tool selector: brush, eraser, pen
- brush size
- mask opacity
- undo/redo
- clear mask

Center:
- MRI viewer area
- segmentation overlay

Right:
- case info
- tumor classification dropdown/radio buttons
- WHO grade radio buttons
- notes textarea
- validation errors

Deliverables:
1. Working frontend pages:
   - login
   - expert dashboard
   - expert annotation page

2. Working FastAPI backend with mock data endpoints.

3. Clean API types shared logically between frontend and backend.

4. Clear TODO comments where real NIfTI editing, PostgreSQL, MinIO, and AI server integration will be added later.

5. Do not overcomplicate the first version. Build a clean foundation.

6. Make sure the project runs locally with clear commands:
Frontend:
npm install
npm run dev

Backend:
pip install -r requirements.txt
uvicorn app.main:app --reload

Important coding rules:
- Use TypeScript types strictly.
- Keep components modular.
- Do not hardcode everything inside pages.
- Use services/API layer.
- Use mock assignment data for now.
- Do not implement final database schema yet.
- Do not expose AI data to normal EXPERT users.
- Prepare the architecture for adding AI_POWERED_EXPERT later.