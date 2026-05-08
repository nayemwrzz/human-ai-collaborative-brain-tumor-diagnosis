import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { Home, Save, Send } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";

import { getExpertAssignment } from "../api/assignmentApi";
import { saveSegmentationDraft, startAnnotation, submitSegmentation } from "../api/annotationApi";
import { finishExpertSession, getExpertSession, runAiDiagnosisForSessionCase } from "../api/expertSessionApi";
import { getTumorTypes, getWhoGrades } from "../api/lookupApi";
import { AIDiagnosisPanel } from "../components/ai/AIDiagnosisPanel";
import { Button } from "../components/ui/Button";
import { DiagnosticForm } from "../components/viewer/DiagnosticForm";
import {
  NiftiSliceViewer,
  type NiftiSliceViewerHandle,
  type SliceInfo,
} from "../components/viewer/NiftiSliceViewer";
import { SegmentationToolbar } from "../components/viewer/SegmentationToolbar";
import { initialAnnotationState, type AnnotationState } from "../stores/annotationStore";
import { getAuthSession } from "../stores/authStore";
import type { AnnotationSubmitResponse, InteractionCounts, SegmentationTool } from "../types/annotation";
import type { AiResult } from "../types/ai";
import type { Modality } from "../types/assignment";
import { formatDuration, secondsBetween } from "../utils/time";

type AnnotationAction =
  | { type: "SET_MODALITY"; value: Modality }
  | { type: "SET_TOOL"; value: SegmentationTool }
  | { type: "SET_BRUSH_SIZE"; value: number }
  | { type: "SET_MASK_OPACITY"; value: number }
  | { type: "SET_MASK_EXISTS"; value: boolean }
  | { type: "SET_SEGMENTATION_KEY"; value: string | null }
  | { type: "SET_TUMOR_TYPE_ID"; value: number }
  | { type: "SET_WHO_GRADE_ID"; value: number }
  | { type: "SET_NOTES"; value: string }
  | { type: "SET_DIAGNOSTIC"; tumorTypeId: number | null; gradeId: number | null; notes: string }
  | { type: "INCREMENT"; counter: keyof InteractionCounts }
  | { type: "RESET" };

type TimerState = "NOT_STARTED" | "RUNNING" | "PAUSED" | "STOPPED" | "SUBMITTED";

function annotationReducer(state: AnnotationState, action: AnnotationAction): AnnotationState {
  switch (action.type) {
    case "SET_MODALITY":
      return { ...state, activeModality: action.value };
    case "SET_TOOL":
      return { ...state, activeTool: action.value };
    case "SET_BRUSH_SIZE":
      return { ...state, brushSize: Math.max(0, Math.min(10, action.value)) };
    case "SET_MASK_OPACITY":
      return { ...state, maskOpacity: action.value };
    case "SET_MASK_EXISTS":
      return { ...state, maskExists: action.value };
    case "SET_SEGMENTATION_KEY":
      return { ...state, segmentationObjectKey: action.value, maskExists: Boolean(action.value) || state.maskExists };
    case "SET_TUMOR_TYPE_ID":
      return { ...state, selectedTumorTypeId: action.value };
    case "SET_WHO_GRADE_ID":
      return { ...state, selectedWhoGradeId: action.value };
    case "SET_NOTES":
      return { ...state, notes: action.value };
    case "SET_DIAGNOSTIC":
      return {
        ...state,
        selectedTumorTypeId: action.tumorTypeId ?? 0,
        selectedWhoGradeId: action.gradeId ?? 0,
        notes: action.notes,
      };
    case "INCREMENT":
      return {
        ...state,
        interactionCounts: {
          ...state.interactionCounts,
          [action.counter]: state.interactionCounts[action.counter] + 1,
        },
      };
    case "RESET":
      return initialAnnotationState;
  }
}

export function ExpertAnnotationPage() {
  const { assignmentId } = useParams<{ assignmentId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const viewerRef = useRef<NiftiSliceViewerHandle | null>(null);
  const startRequestedRef = useRef(false);
  const [state, dispatch] = useReducer(annotationReducer, initialAnnotationState);
  const [startedAt, setStartedAt] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [timerState, setTimerState] = useState<TimerState>("NOT_STARTED");
  const [submitAttempted, setSubmitAttempted] = useState(false);
  const [sliceInfo, setSliceInfo] = useState<SliceInfo>({ currentSlice: 0, totalSlices: 0 });
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [submittedMetrics, setSubmittedMetrics] = useState<AnnotationSubmitResponse["metrics"]>(null);
  const [aiResult, setAiResult] = useState<AiResult | null>(null);
  const authSession = getAuthSession();

  const assignmentQuery = useQuery({
    queryKey: ["expertAssignment", assignmentId],
    queryFn: () => getExpertAssignment(assignmentId ?? ""),
    enabled: Boolean(assignmentId),
  });
  const expertSessionQuery = useQuery({
    queryKey: ["expertSession", assignmentQuery.data?.expertSessionId],
    queryFn: () => getExpertSession(assignmentQuery.data?.expertSessionId ?? ""),
    enabled: Boolean(assignmentQuery.data?.expertSessionId),
  });
  const tumorTypesQuery = useQuery({ queryKey: ["tumorTypes"], queryFn: getTumorTypes });
  const whoGradesQuery = useQuery({ queryKey: ["whoGrades"], queryFn: getWhoGrades });
  const isAiPoweredExpert = authSession?.user.role === "AI_POWERED_EXPERT";
  const activeSessionCase = useMemo(
    () => (expertSessionQuery.data?.cases ?? []).find((item) => item.assignmentId === assignmentId) ?? null,
    [expertSessionQuery.data?.cases, assignmentId],
  );

  const startMutation = useMutation({
    mutationFn: () => startAnnotation(assignmentId ?? ""),
    onSuccess: (response) => {
      setStartedAt(response.startedAt);
      setTimerState("RUNNING");
      setSessionId(response.sessionId);
      dispatch({ type: "SET_SEGMENTATION_KEY", value: response.draftSegmentationObjectKey ?? null });
    },
  });

  const submitErrors = useMemo(() => {
    const errors: string[] = [];
    if (!state.maskExists || !viewerRef.current?.hasMask()) {
      errors.push("Segment at least one voxel before submitting.");
    }
    if (!state.selectedTumorTypeId) {
      errors.push("Select tumor classification.");
    }
    if (!state.selectedWhoGradeId) {
      errors.push("Select WHO grade.");
    }
    return errors;
  }, [state.maskExists, state.selectedTumorTypeId, state.selectedWhoGradeId]);

  const createMaskFormData = useCallback((kind: "draft" | "final"): FormData => {
    if (!sessionId || !viewerRef.current) {
      throw new Error("Missing annotation session or viewer");
    }
    const maskFile = viewerRef.current.getMaskFile();
    const maskShape = viewerRef.current.getMaskShape();
    const sourceFileId = viewerRef.current.getSourceFileId();
    if (!maskFile || !maskShape || !sourceFileId) {
      throw new Error("Mask or source MRI is not ready");
    }
    const formData = new FormData();
    formData.append("session_id", sessionId);
    formData.append("mask_file", maskFile);
    formData.append("mask_shape", JSON.stringify(maskShape));
    formData.append("source_file_id", sourceFileId);
    formData.append("slice_start", String(assignmentQuery.data?.annotationSliceStart ?? 55));
    formData.append("slice_end", String(assignmentQuery.data?.annotationSliceEnd ?? 100));
    formData.append("slice_indices", JSON.stringify(assignmentQuery.data?.annotationSliceIndices ?? [55, 60, 65, 70, 75, 80, 85, 90, 95, 100]));
    formData.append("current_slice", String(viewerRef.current.getCurrentSlice()));
    formData.append("brush_draw_count", String(state.interactionCounts.brushDrawCount));
    formData.append("erase_count", String(state.interactionCounts.eraseCount));
    formData.append("undo_count", String(state.interactionCounts.undoCount));
    formData.append("redo_count", String(state.interactionCounts.redoCount));
    formData.append("save_count", String(kind === "draft" ? state.interactionCounts.saveCount + 1 : state.interactionCounts.saveCount));
    formData.append("slice_navigation_count", String(state.interactionCounts.sliceNavigationCount));
    formData.append("notes", state.notes);
    return formData;
  }, [sessionId, state.interactionCounts, state.notes]);

  const saveMutation = useMutation({
    mutationFn: () => {
      if (!assignmentId) {
        throw new Error("Missing assignment id");
      }
      return saveSegmentationDraft(assignmentId, createMaskFormData("draft"));
    },
    onSuccess: (response) => {
      dispatch({ type: "INCREMENT", counter: "saveCount" });
      dispatch({ type: "SET_SEGMENTATION_KEY", value: response.draftSegmentationObjectKey });
      setStatusMessage("Draft saved.");
    },
  });

  const submitMutation = useMutation({
    mutationFn: () => {
      if (!assignmentId || !startedAt || !state.selectedTumorTypeId || !state.selectedWhoGradeId) {
        throw new Error("Missing submit context");
      }
      const submittedAt = new Date();
      const formData = createMaskFormData("final");
      formData.append("selected_tumor_type_id", String(state.selectedTumorTypeId));
      formData.append("selected_who_grade_id", String(state.selectedWhoGradeId));
      formData.append("started_at", startedAt);
      formData.append("submitted_at", submittedAt.toISOString());
      formData.append("total_time_seconds", String(secondsBetween(startedAt, submittedAt)));
      return submitSegmentation(assignmentId, formData);
    },
    onSuccess: (response) => {
      setSubmittedMetrics(response.metrics ?? null);
      setElapsedSeconds(response.metrics?.totalTimeSeconds ?? (startedAt ? secondsBetween(startedAt) : elapsedSeconds));
      setStartedAt(null);
      setTimerState("SUBMITTED");
      setStatusMessage("Case submitted. Metrics were saved with this session.");
      void queryClient.invalidateQueries({ queryKey: ["expertAssignment", assignmentId] });
      void queryClient.invalidateQueries({ queryKey: ["expertSession", assignmentQuery.data?.expertSessionId] });
      void queryClient.invalidateQueries({ queryKey: ["expertAssignments"] });
    },
  });

  const runAiMutation = useMutation({
    mutationFn: (forceRerun: boolean) => {
      if (!assignmentQuery.data?.expertSessionId || !activeSessionCase?.caseId) {
        throw new Error("Missing expert session case");
      }
      return runAiDiagnosisForSessionCase({
        sessionId: assignmentQuery.data.expertSessionId,
        caseId: activeSessionCase.caseId,
        sliceIndices: assignmentQuery.data.annotationSliceIndices,
        forceRerun,
      });
    },
    onSuccess: (response) => {
      setAiResult(response);
      if (response.classification?.tumorTypeId) {
        dispatch({ type: "SET_TUMOR_TYPE_ID", value: response.classification.tumorTypeId });
      }
      if (response.grading?.whoGradeId) {
        dispatch({ type: "SET_WHO_GRADE_ID", value: response.grading.whoGradeId });
      }
      setStatusMessage("AI diagnosis loaded. You can review and edit the mask.");
      void queryClient.invalidateQueries({ queryKey: ["expertAssignment", assignmentId] });
      void queryClient.invalidateQueries({ queryKey: ["expertSession", assignmentQuery.data?.expertSessionId] });
    },
  });
  const finishSessionMutation = useMutation({
    mutationFn: () => finishExpertSession(assignmentQuery.data?.expertSessionId ?? ""),
    onSuccess: () => {
      setStatusMessage("Session finished.");
      void queryClient.invalidateQueries({ queryKey: ["expertSession", assignmentQuery.data?.expertSessionId] });
      void queryClient.invalidateQueries({ queryKey: ["expertSessions"] });
      if (assignmentQuery.data?.expertSessionId) {
        navigate(`/expert/sessions/${assignmentQuery.data.expertSessionId}`);
      }
    },
  });

  useEffect(() => {
    if (assignmentQuery.data && !assignmentQuery.data.readOnly && assignmentQuery.data.status !== "SUBMITTED" && !startRequestedRef.current) {
      startRequestedRef.current = true;
      setStartedAt(assignmentQuery.data.startedAt ?? null);
      startMutation.mutate();
    }
  }, [assignmentQuery.data]);

  useEffect(() => {
    if (assignmentQuery.data?.readOnly) {
      dispatch({
        type: "SET_DIAGNOSTIC",
        tumorTypeId: assignmentQuery.data.expertFinalTumorTypeId ?? null,
        gradeId: assignmentQuery.data.expertFinalGradeId ?? null,
        notes: assignmentQuery.data.expertNotes ?? "",
      });
      setSubmittedMetrics(assignmentQuery.data.metrics ?? null);
      setElapsedSeconds(assignmentQuery.data.metrics?.totalTimeSeconds ?? 0);
      setStartedAt(null);
      setTimerState("SUBMITTED");
    }
    if (assignmentQuery.data?.aiResult) {
      setAiResult(assignmentQuery.data.aiResult);
      if (!assignmentQuery.data.expertFinalTumorTypeId && assignmentQuery.data.aiResult.classification?.tumorTypeId) {
        dispatch({ type: "SET_TUMOR_TYPE_ID", value: assignmentQuery.data.aiResult.classification.tumorTypeId });
      }
      if (!assignmentQuery.data.expertFinalGradeId && assignmentQuery.data.aiResult.grading?.whoGradeId) {
        dispatch({ type: "SET_WHO_GRADE_ID", value: assignmentQuery.data.aiResult.grading.whoGradeId });
      }
    }
  }, [assignmentQuery.data]);

  useEffect(() => {
    startRequestedRef.current = false;
    setStartedAt(null);
    setSessionId(null);
    setElapsedSeconds(0);
    setTimerState("NOT_STARTED");
    setSubmitAttempted(false);
    setSliceInfo({ currentSlice: 0, totalSlices: 0 });
    setStatusMessage(null);
    setSubmittedMetrics(null);
    setAiResult(null);
    dispatch({ type: "RESET" });
  }, [assignmentId]);

  useEffect(() => {
    if (!startedAt || timerState !== "RUNNING") {
      return;
    }
    setElapsedSeconds(secondsBetween(startedAt));
    const interval = window.setInterval(() => setElapsedSeconds(secondsBetween(startedAt)), 1000);
    return () => window.clearInterval(interval);
  }, [startedAt, timerState]);

  const handleSliceInfoChange = useCallback((info: SliceInfo) => setSliceInfo(info), []);
  const handleSliceNavigation = useCallback(() => dispatch({ type: "INCREMENT", counter: "sliceNavigationCount" }), []);
  const handleMaskChanged = useCallback((hasMask: boolean) => dispatch({ type: "SET_MASK_EXISTS", value: hasMask }), []);

  function handleStrokeComplete(tool: SegmentationTool): void {
    dispatch({ type: "INCREMENT", counter: tool === "ERASER" ? "eraseCount" : "brushDrawCount" });
  }

  function handleUndo(): void {
    if (viewerRef.current?.undo()) {
      dispatch({ type: "INCREMENT", counter: "undoCount" });
    }
  }

  function handleRedo(): void {
    if (viewerRef.current?.redo()) {
      dispatch({ type: "INCREMENT", counter: "redoCount" });
    }
  }

  function handleSave(): void {
    if (assignmentQuery.data?.readOnly) {
      setStatusMessage("Submitted cases are read-only.");
      return;
    }
    if (!viewerRef.current?.hasMask()) {
      setStatusMessage("Draw a mask before saving a draft.");
      return;
    }
    saveMutation.mutate();
  }

  function handleSubmit(): void {
    if (assignmentQuery.data?.readOnly) {
      setStatusMessage("Submitted cases are read-only.");
      return;
    }
    if (submittedMetrics) {
      return;
    }
    setSubmitAttempted(true);
    if (submitErrors.length > 0) {
      return;
    }
    if (window.confirm("Submit final segmentation? You will not be able to edit this submission from the expert workspace.")) {
      submitMutation.mutate();
    }
  }

  if (!assignmentId) {
    return <main className="p-6 text-red-700">Missing assignment id.</main>;
  }
  if (assignmentQuery.isLoading) {
    return <main className="p-6 text-clinical-muted">Loading assignment...</main>;
  }
  if (assignmentQuery.isError || !assignmentQuery.data) {
    return <main className="p-6 text-red-700">Could not load assignment.</main>;
  }

  const assignment = assignmentQuery.data;
  const isReadOnly = assignment.readOnly || assignment.status === "SUBMITTED";
  const visibleErrors = submitAttempted ? submitErrors : [];
  const sessionCases = [...(expertSessionQuery.data?.cases ?? [])].sort((a, b) => a.orderIndex - b.orderIndex);
  const currentSessionIndex = sessionCases.findIndex((item) => item.assignmentId === assignment.assignmentId);
  const previousSessionCase = currentSessionIndex > 0 ? sessionCases[currentSessionIndex - 1] : null;
  const nextSessionCase = currentSessionIndex >= 0 && currentSessionIndex < sessionCases.length - 1 ? sessionCases[currentSessionIndex + 1] : null;
  const sessionCasesWithCurrentState = sessionCases.map((item) =>
    item.assignmentId === assignment.assignmentId && (submittedMetrics || isReadOnly) ? { ...item, status: "SUBMITTED" as const, readOnly: true } : item,
  );
  const allSessionCasesSubmitted =
    sessionCasesWithCurrentState.length > 0 &&
    sessionCasesWithCurrentState.every((item) => item.status === "SUBMITTED" || item.status === "APPROVED");
  const initialMaskDownloadUrl = assignment.finalSegmentationDownloadUrl ?? assignment.draftSegmentationDownloadUrl ?? aiResult?.segmentation?.downloadUrl ?? null;
  const initialMaskFileId = assignment.finalSegmentationFileId ?? assignment.draftSegmentationFileId ?? aiResult?.segmentation?.storageObjectId ?? null;
  const initialMaskSource = assignment.finalSegmentationDownloadUrl
    ? "final"
    : assignment.draftSegmentationDownloadUrl
      ? "draft"
      : aiResult?.segmentation?.downloadUrl
        ? "ai"
        : null;
  const visibleTumorTypes = (tumorTypesQuery.data ?? []).filter(
    (tumorType) => !["GLIOMA", "MENINGIOMA", "PITUITARY", "OTHER"].includes(tumorType.code),
  );

  return (
    <main className="flex h-[calc(100vh-4rem)] flex-col overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-clinical-line bg-white px-6 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 className="text-xl font-semibold text-clinical-ink">{assignment.caseId}</h2>
          <p className="text-sm text-clinical-muted">
            Patient {assignment.anonymizedPatientId} · Slice {sliceInfo.currentSlice} · Selected slices {(assignment.annotationSliceIndices?.length ? assignment.annotationSliceIndices : [assignment.annotationSliceStart, assignment.annotationSliceEnd]).join(", ")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {statusMessage && <span className="text-sm text-clinical-muted">{statusMessage}</span>}
          <span className="rounded-md border border-clinical-line bg-clinical-panel px-3 py-2 font-mono text-sm">
            {formatDuration(elapsedSeconds)}
          </span>
          {timerState === "SUBMITTED" && <span className="text-xs font-semibold uppercase tracking-wide text-clinical-muted">Final time</span>}
          {!isReadOnly && (
            <>
              <Button variant="secondary" onClick={handleSave} disabled={saveMutation.isPending || !sessionId}>
                <Save className="h-4 w-4" />
                Save draft
              </Button>
              <Button onClick={handleSubmit} disabled={submitMutation.isPending || !sessionId || Boolean(submittedMetrics)}>
                <Send className="h-4 w-4" />
                Submit case
              </Button>
            </>
          )}
          {nextSessionCase && submittedMetrics && (
            <Button variant="secondary" onClick={() => navigate(`/expert/annotation/${nextSessionCase.assignmentId}`)}>
              Next case
            </Button>
          )}
          {assignment.expertSessionId && allSessionCasesSubmitted && (
            <Button onClick={() => finishSessionMutation.mutate()} disabled={finishSessionMutation.isPending}>
              Submit Final Session
            </Button>
          )}
          <Button variant="secondary" onClick={() => navigate("/expert/dashboard")}>
            <Home className="h-4 w-4" />
            Dashboard
          </Button>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden lg:grid-cols-[18rem_minmax(0,1fr)_22rem]">
        <aside className="min-h-0 overflow-y-auto border-r border-clinical-line bg-white">
          {sessionCases.length > 0 && (
            <section className="border-b border-clinical-line p-4">
              <h2 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">Session cases</h2>
              <p className="mt-1 text-sm font-medium text-clinical-ink">{expertSessionQuery.data?.sessionName}</p>
              <div className="mt-3 space-y-2">
                {sessionCases.map((item) => (
                  <button
                    key={item.assignmentId}
                    className={`w-full rounded-md border px-3 py-2 text-left text-sm ${
                      item.assignmentId === assignment.assignmentId
                        ? "border-clinical-blue bg-blue-50 text-clinical-ink"
                        : "border-clinical-line text-clinical-muted hover:bg-clinical-panel"
                    }`}
                    type="button"
                    onClick={() => navigate(`/expert/annotation/${item.assignmentId}`)}
                  >
                    <span className="block font-semibold">
                      Case {item.orderIndex}: {item.caseCode}
                    </span>
                    <span className="text-xs">{item.status}</span>
                  </button>
                ))}
              </div>
              <div className="mt-3 flex gap-2">
                <Button variant="secondary" disabled={!previousSessionCase} onClick={() => previousSessionCase && navigate(`/expert/annotation/${previousSessionCase.assignmentId}`)}>
                  Previous
                </Button>
                <Button variant="secondary" disabled={!nextSessionCase} onClick={() => nextSessionCase && navigate(`/expert/annotation/${nextSessionCase.assignmentId}`)}>
                  Next
                </Button>
              </div>
            </section>
          )}
          <SegmentationToolbar
            availableModalities={assignment.availableModalities}
            activeModality={state.activeModality}
            activeTool={state.activeTool}
            brushSize={state.brushSize}
            maskOpacity={state.maskOpacity}
            onModalityChange={(value) => dispatch({ type: "SET_MODALITY", value })}
            onToolChange={(value) => dispatch({ type: "SET_TOOL", value })}
            onBrushSizeChange={(value) => dispatch({ type: "SET_BRUSH_SIZE", value })}
            onMaskOpacityChange={(value) => dispatch({ type: "SET_MASK_OPACITY", value })}
            disabled={isReadOnly}
          />
        </aside>

        <NiftiSliceViewer
          ref={viewerRef}
          files={assignment.files}
          initialMaskDownloadUrl={initialMaskDownloadUrl}
          initialMaskFileId={initialMaskFileId}
          initialMaskSource={initialMaskSource}
          sliceStart={assignment.annotationSliceStart}
          sliceEnd={assignment.annotationSliceEnd}
          sliceIndices={assignment.annotationSliceIndices}
          activeModality={state.activeModality}
          activeTool={state.activeTool}
          brushSize={state.brushSize}
          overlayOpacity={state.maskOpacity}
          readOnly={isReadOnly}
          onToolChange={(value) => dispatch({ type: "SET_TOOL", value })}
          onBrushSizeChange={(value) => dispatch({ type: "SET_BRUSH_SIZE", value })}
          onStrokeComplete={handleStrokeComplete}
          onMaskChanged={handleMaskChanged}
          onSliceInfoChange={handleSliceInfoChange}
          onSliceNavigation={handleSliceNavigation}
          onUndoRequest={handleUndo}
          onRedoRequest={handleRedo}
        />

        <aside className="min-h-0 overflow-y-auto border-l border-clinical-line bg-white p-5">
          {isAiPoweredExpert && assignment.expertSessionId && (
            <div className="mb-6">
              <AIDiagnosisPanel
                aiResult={aiResult}
                running={runAiMutation.isPending}
                disabled={isReadOnly}
                error={runAiMutation.error instanceof Error ? runAiMutation.error.message : null}
                onRun={() => runAiMutation.mutate(false)}
                onRerun={() => runAiMutation.mutate(true)}
              />
            </div>
          )}

          <DiagnosticForm
            tumorTypes={visibleTumorTypes}
            whoGrades={whoGradesQuery.data ?? []}
            selectedTumorTypeId={state.selectedTumorTypeId}
            selectedWhoGradeId={state.selectedWhoGradeId}
            validationErrors={visibleErrors}
            onTumorTypeChange={(value) => dispatch({ type: "SET_TUMOR_TYPE_ID", value })}
            onWhoGradeChange={(value) => dispatch({ type: "SET_WHO_GRADE_ID", value })}
            disabled={isReadOnly}
          />

        </aside>
      </div>
    </main>
  );
}
