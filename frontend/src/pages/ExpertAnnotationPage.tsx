import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { Home, Save, Send } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";

import { getExpertAssignment } from "../api/assignmentApi";
import { saveSegmentationDraft, startAnnotation, submitSegmentation } from "../api/annotationApi";
import { getExpertSession } from "../api/expertSessionApi";
import { getTumorTypes, getWhoGrades } from "../api/lookupApi";
import { Button } from "../components/ui/Button";
import { DiagnosticForm } from "../components/viewer/DiagnosticForm";
import {
  NiftiSliceViewer,
  type NiftiSliceViewerHandle,
  type SliceInfo,
} from "../components/viewer/NiftiSliceViewer";
import { SegmentationToolbar } from "../components/viewer/SegmentationToolbar";
import { initialAnnotationState, type AnnotationState } from "../stores/annotationStore";
import type { AnnotationSubmitResponse, InteractionCounts, SegmentationTool } from "../types/annotation";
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
      return { ...state, brushSize: action.value };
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
    dispatch({ type: "SET_MASK_EXISTS", value: true });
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

  function clearCurrentSlice(): void {
    if (window.confirm("Clear the segmentation mask on the current slice?") && viewerRef.current?.clearCurrentSlice()) {
      setStatusMessage("Current slice mask cleared.");
    }
  }

  function clearFullMask(): void {
    if (window.confirm("Clear the full 3D segmentation mask for every slice?") && viewerRef.current?.clearFullMask()) {
      setStatusMessage("Full mask cleared.");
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
  const perSliceDice = submittedMetrics?.perSliceDice ?? [];
  const perSliceAverage = perSliceDice.length > 0 ? perSliceDice.reduce((sum, item) => sum + item.diceScore, 0) / perSliceDice.length : null;
  const bestSlice = perSliceDice.length > 0 ? perSliceDice.reduce((best, item) => (item.diceScore > best.diceScore ? item : best), perSliceDice[0]) : null;
  const worstSlice = perSliceDice.length > 0 ? perSliceDice.reduce((worst, item) => (item.diceScore < worst.diceScore ? item : worst), perSliceDice[0]) : null;

  return (
    <main className="flex min-h-[calc(100vh-4rem)] flex-col">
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
                Submit final
              </Button>
            </>
          )}
          {nextSessionCase && submittedMetrics && (
            <Button variant="secondary" onClick={() => navigate(`/expert/annotation/${nextSessionCase.assignmentId}`)}>
              Next case
            </Button>
          )}
          <Button variant="secondary" onClick={() => navigate("/expert/dashboard")}>
            <Home className="h-4 w-4" />
            Dashboard
          </Button>
        </div>
      </div>

      <div className="grid flex-1 grid-cols-1 lg:grid-cols-[18rem_minmax(0,1fr)_22rem]">
        <aside className="border-r border-clinical-line bg-white">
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
            onUndo={handleUndo}
            onRedo={handleRedo}
            onClearMask={clearCurrentSlice}
            onClearFullMask={clearFullMask}
            disabled={isReadOnly}
          />
        </aside>

        <NiftiSliceViewer
          ref={viewerRef}
          files={assignment.files}
          initialMaskDownloadUrl={assignment.finalSegmentationDownloadUrl ?? assignment.draftSegmentationDownloadUrl ?? null}
          initialMaskFileId={assignment.finalSegmentationFileId ?? assignment.draftSegmentationFileId ?? null}
          sliceStart={assignment.annotationSliceStart}
          sliceEnd={assignment.annotationSliceEnd}
          sliceIndices={assignment.annotationSliceIndices}
          activeModality={state.activeModality}
          activeTool={state.activeTool}
          brushSize={state.brushSize}
          overlayOpacity={state.maskOpacity}
          readOnly={isReadOnly}
          onStrokeComplete={handleStrokeComplete}
          onMaskChanged={handleMaskChanged}
          onSliceInfoChange={handleSliceInfoChange}
          onSliceNavigation={handleSliceNavigation}
        />

        <aside className="border-l border-clinical-line bg-white p-5">
          <DiagnosticForm
            tumorTypes={tumorTypesQuery.data ?? []}
            whoGrades={whoGradesQuery.data ?? []}
            selectedTumorTypeId={state.selectedTumorTypeId}
            selectedWhoGradeId={state.selectedWhoGradeId}
            validationErrors={visibleErrors}
            onTumorTypeChange={(value) => dispatch({ type: "SET_TUMOR_TYPE_ID", value })}
            onWhoGradeChange={(value) => dispatch({ type: "SET_WHO_GRADE_ID", value })}
            disabled={isReadOnly}
          />

          {submittedMetrics && (
            <section className="mt-6 rounded-md border border-clinical-line bg-clinical-panel p-4 text-sm">
              <p className="font-semibold text-clinical-ink">Performance metrics</p>
              <dl className="mt-3 space-y-2">
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Dice</dt>
                  <dd className="font-medium">{submittedMetrics.diceScore?.toFixed(3) ?? "-"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">IoU</dt>
                  <dd className="font-medium">{submittedMetrics.iouScore?.toFixed(3) ?? "-"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Precision</dt>
                  <dd className="font-medium">{submittedMetrics.precisionScore?.toFixed(3) ?? "-"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Recall</dt>
                  <dd className="font-medium">{submittedMetrics.recallScore?.toFixed(3) ?? "-"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Classification</dt>
                  <dd className="font-medium">
                    {submittedMetrics.classificationCorrect === null || submittedMetrics.classificationCorrect === undefined
                      ? "-"
                      : submittedMetrics.classificationCorrect
                        ? "Correct"
                        : "Incorrect"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">WHO grade</dt>
                  <dd className="font-medium">
                    {submittedMetrics.gradeCorrect === null || submittedMetrics.gradeCorrect === undefined
                      ? "-"
                      : submittedMetrics.gradeCorrect
                        ? "Correct"
                        : "Incorrect"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Time/case</dt>
                  <dd className="font-medium">{submittedMetrics.totalTimeSeconds ? formatDuration(submittedMetrics.totalTimeSeconds) : "-"}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-clinical-muted">Time/slice</dt>
                  <dd className="font-medium">{submittedMetrics.averageTimePerSliceSeconds ? formatDuration(submittedMetrics.averageTimePerSliceSeconds) : "-"}</dd>
                </div>
              </dl>
              {perSliceDice.length > 0 && (
                <div className="mt-4 border-t border-clinical-line pt-4">
                  <p className="font-semibold text-clinical-ink">Per-Slice Dice</p>
                  <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                    <span>Avg: {perSliceAverage?.toFixed(3) ?? "-"}</span>
                    <span>Best: {bestSlice ? `${bestSlice.sliceIndex} (${bestSlice.diceScore.toFixed(3)})` : "-"}</span>
                    <span>Worst: {worstSlice ? `${worstSlice.sliceIndex} (${worstSlice.diceScore.toFixed(3)})` : "-"}</span>
                  </div>
                  <div className="mt-3 max-h-52 overflow-auto rounded-md border border-clinical-line bg-white">
                    <div className="grid grid-cols-3 gap-2 bg-clinical-panel px-3 py-2 text-xs font-semibold text-clinical-muted">
                      <span>Slice</span><span>Dice</span><span>Note</span>
                    </div>
                    {perSliceDice.map((item) => (
                      <div key={item.sliceIndex} className="grid grid-cols-3 gap-2 border-t border-clinical-line px-3 py-2 text-xs">
                        <span>{item.sliceIndex}</span>
                        <span>{item.diceScore.toFixed(3)}</span>
                        <span>{item.bothEmpty ? "both empty" : ""}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {nextSessionCase && (
                <Button className="mt-4 w-full" onClick={() => navigate(`/expert/annotation/${nextSessionCase.assignmentId}`)}>
                  Continue to next case
                </Button>
              )}
              <Button className="mt-3 w-full" variant="secondary" onClick={() => navigate("/expert/dashboard")}>
                Back to dashboard
              </Button>
            </section>
          )}

          <section className="mt-6 rounded-md border border-clinical-line p-4 text-xs text-clinical-muted">
            <p className="font-semibold text-clinical-ink">Interaction counts</p>
            <p className="mt-2">Brush: {state.interactionCounts.brushDrawCount}</p>
            <p>Erase: {state.interactionCounts.eraseCount}</p>
            <p>Undo: {state.interactionCounts.undoCount}</p>
            <p>Redo: {state.interactionCounts.redoCount}</p>
            <p>Save: {state.interactionCounts.saveCount}</p>
            <p>Slice navigation: {state.interactionCounts.sliceNavigationCount}</p>
          </section>
        </aside>
      </div>
    </main>
  );
}
