import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { deleteExpertSession, finishExpertSession, getExpertSession } from "../api/expertSessionApi";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { formatBooleanMetric, formatMetric, formatPercent } from "../utils/metricsFormat";
import { formatDate, formatDuration } from "../utils/time";

export function ExpertSessionDetailPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const sessionQuery = useQuery({
    queryKey: ["expertSession", sessionId],
    queryFn: () => getExpertSession(sessionId ?? ""),
    enabled: Boolean(sessionId),
  });
  const finishMutation = useMutation({
    mutationFn: () => finishExpertSession(sessionId ?? ""),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["expertSession", sessionId] });
      void queryClient.invalidateQueries({ queryKey: ["expertSessions"] });
    },
  });
  const deleteMutation = useMutation({
    mutationFn: () => deleteExpertSession(sessionId ?? ""),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["expertSessions"] });
      navigate("/expert/sessions");
    },
  });

  if (!sessionId) {
    return <main className="p-6 text-red-700">Missing session id.</main>;
  }
  if (sessionQuery.isLoading) {
    return <main className="p-6 text-clinical-muted">Loading session...</main>;
  }
  if (sessionQuery.isError || !sessionQuery.data) {
    return <main className="p-6 text-red-700">Could not load session.</main>;
  }

  const session = sessionQuery.data;
  const summary = session.summary;
  const isAiAssisted = session.studyArm === "AI_ASSISTED";
  const allCasesSubmitted = session.cases.length > 0 && session.cases.every((item) => item.status === "SUBMITTED" || item.status === "APPROVED");

  function handleFinishSession(): void {
    if (!allCasesSubmitted) {
      return;
    }
    finishMutation.mutate();
  }

  function handleDeleteSession(): void {
    if (window.confirm(`Delete session "${session.sessionName}"? This removes it from your session list and frees its cases for a new session.`)) {
      deleteMutation.mutate();
    }
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">{session.sessionName}</h2>
          <p className="mt-1 text-sm text-clinical-muted">
            {session.studyArm} · {formatDate(session.startedAt)} · slices {session.sliceIndices.join(", ")}
          </p>
          {summary && <div className="mt-3"><StatusBadge status={summary.status} /></div>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            onClick={handleFinishSession}
            disabled={!allCasesSubmitted || finishMutation.isPending}
            title={allCasesSubmitted ? "Finish this session" : "Submit every case before finishing the session"}
          >
            Submit Final Session
          </Button>
          <Button variant="secondary" onClick={handleDeleteSession} disabled={deleteMutation.isPending}>
            Delete Session
          </Button>
          <Link to="/expert/sessions"><Button variant="secondary">Back to Sessions</Button></Link>
        </div>
      </div>

      {summary && (
        <section className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <MetricCard label="Progress" value={summary.progressText} />
          <MetricCard label="Avg Dice" value={formatMetric(summary.avgDice)} />
          <MetricCard label="Avg IoU" value={formatMetric(summary.avgIou)} />
          <MetricCard label="Precision" value={formatMetric(summary.avgPrecision)} />
          <MetricCard label="Recall" value={formatMetric(summary.avgRecall)} />
          <MetricCard label="Class Acc." value={formatPercent(summary.classificationAccuracy)} />
          <MetricCard label="Grade Acc." value={formatPercent(summary.gradeAccuracy)} />
          <MetricCard label="Avg Grade Error" value={formatMetric(summary.avgGradeAbsoluteError)} />
          <MetricCard label="Avg Time/Case" value={summary.avgTimePerCaseSeconds ? formatDuration(summary.avgTimePerCaseSeconds) : "-"} />
          <MetricCard label="Avg Time/Slice" value={summary.avgTimePerSliceSeconds ? formatDuration(summary.avgTimePerSliceSeconds) : "-"} />
          <MetricCard label="Total Time" value={summary.totalSessionTimeSeconds ? formatDuration(summary.totalSessionTimeSeconds) : "-"} />
          {isAiAssisted && (
            <>
              <MetricCard label="Avg AI Dice" value={formatMetric(summary.avgAiDice)} />
              <MetricCard label="Reviewed Dice" value={formatMetric(summary.avgReviewedDice)} />
              <MetricCard label="Dice Δ" value={formatDelta(summary.avgDiceImprovement)} />
              <MetricCard label="Avg AI IoU" value={formatMetric(summary.avgAiIou)} />
              <MetricCard label="Reviewed IoU" value={formatMetric(summary.avgReviewedIou)} />
              <MetricCard label="IoU Δ" value={formatDelta(summary.avgIouImprovement)} />
              <MetricCard label="AI Class Acc." value={formatPercent(summary.aiClassificationAccuracy)} />
              <MetricCard label="AI Grade Acc." value={formatPercent(summary.aiGradeAccuracy)} />
            </>
          )}
        </section>
      )}

      <section className="overflow-hidden rounded-lg border border-clinical-line bg-white shadow-sm">
        <div className={`grid gap-3 bg-clinical-panel px-4 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted ${isAiAssisted ? "grid-cols-[repeat(14,minmax(0,1fr))]" : "grid-cols-11"}`}>
          {isAiAssisted
            ? <><span>Case</span><span>Status</span><span>AI Dice</span><span>Reviewed</span><span>Dice Δ</span><span>AI IoU</span><span>Reviewed IoU</span><span>AI Class</span><span>Expert Class</span><span>AI Grade</span><span>Expert Grade</span><span>Time</span><span>Time/Slice</span><span>Action</span></>
            : <><span>Case</span><span>Status</span><span>Time</span><span>Time/Slice</span><span>Dice</span><span>IoU</span><span>Precision</span><span>Recall</span><span>Class</span><span>Grade</span><span>Action</span></>}
        </div>
        {session.cases.map((item) => isAiAssisted ? (
          <div key={item.assignmentId} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-4 text-sm lg:grid-cols-[repeat(14,minmax(0,1fr))] lg:items-center">
            <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
            <StatusBadge status={item.status} />
            <span>{formatMetric(item.aiDiceScore)}</span>
            <span>{formatMetric(item.reviewedDiceScore ?? item.diceScore)}</span>
            <span>{formatDelta(item.diceImprovement)}</span>
            <span>{formatMetric(item.aiIouScore)}</span>
            <span>{formatMetric(item.reviewedIouScore ?? item.iouScore)}</span>
            <span>{formatBooleanMetric(item.aiClassificationCorrect)}</span>
            <span>{formatBooleanMetric(item.classificationCorrect)}</span>
            <span>{formatBooleanMetric(item.aiGradeCorrect)}</span>
            <span>{formatBooleanMetric(item.gradeCorrect)}</span>
            <span>{item.totalTimeSeconds ? formatDuration(item.totalTimeSeconds) : "-"}</span>
            <span>{item.averageTimePerSliceSeconds ? formatDuration(item.averageTimePerSliceSeconds) : "-"}</span>
            <Link to={`/expert/annotation/${item.assignmentId}`} className="text-clinical-blue hover:underline">
              {item.readOnly ? "View" : "Continue"}
            </Link>
          </div>
        ) : (
          <div key={item.assignmentId} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-4 text-sm lg:grid-cols-11 lg:items-center">
            <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
            <StatusBadge status={item.status} />
            <span>{item.totalTimeSeconds ? formatDuration(item.totalTimeSeconds) : "-"}</span>
            <span>{item.averageTimePerSliceSeconds ? formatDuration(item.averageTimePerSliceSeconds) : "-"}</span>
            <span>{formatMetric(item.diceScore)}</span>
            <span>{formatMetric(item.iouScore)}</span>
            <span>{formatMetric(item.precisionScore)}</span>
            <span>{formatMetric(item.recallScore)}</span>
            <span>{formatBooleanMetric(item.classificationCorrect)}</span>
            <span>{formatBooleanMetric(item.gradeCorrect)} {item.gradeAbsoluteError !== null && item.gradeAbsoluteError !== undefined ? `(err ${item.gradeAbsoluteError})` : ""}</span>
            <Link to={`/expert/annotation/${item.assignmentId}`} className="text-clinical-blue hover:underline">
              {item.readOnly ? "View" : "Continue"}
            </Link>
          </div>
        ))}
      </section>
    </main>
  );
}

function formatDelta(value?: number | null): string {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${value >= 0 ? "+" : ""}${value.toFixed(3)}`;
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-clinical-line bg-white p-4 shadow-sm">
      <p className="text-sm text-clinical-muted">{label}</p>
      <p className="mt-1 text-lg font-semibold text-clinical-ink">{value}</p>
    </div>
  );
}
