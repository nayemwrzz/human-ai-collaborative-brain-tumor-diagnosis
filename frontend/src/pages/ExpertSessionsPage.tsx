import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { deleteExpertSession, getExpertSessions } from "../api/expertSessionApi";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { formatMetric, formatPercent } from "../utils/metricsFormat";
import { formatDate, formatDuration } from "../utils/time";

export function ExpertSessionsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const sessionsQuery = useQuery({ queryKey: ["expertSessions"], queryFn: getExpertSessions });
  const deleteMutation = useMutation({
    mutationFn: deleteExpertSession,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["expertSessions"] });
    },
  });

  function handleDelete(sessionId: string, sessionName: string): void {
    if (window.confirm(`Delete session "${sessionName}"? This removes it from your session list and frees its cases for a new session.`)) {
      deleteMutation.mutate(sessionId);
    }
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">My sessions</h2>
          <p className="mt-1 text-sm text-clinical-muted">Session progress, performance, and saved case submissions.</p>
        </div>
        <Button onClick={() => navigate("/expert/case-queue")}>Start New Session</Button>
      </div>

      {sessionsQuery.isLoading && <div className="rounded-md border border-clinical-line bg-white p-5 text-sm text-clinical-muted">Loading sessions...</div>}
      {sessionsQuery.isError && <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">Could not load sessions.</div>}

      <div className="grid gap-4">
        {sessionsQuery.data?.map((session) => (
          <section key={session.sessionId} className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
            <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
              <div>
                <h3 className="text-lg font-semibold text-clinical-ink">{session.sessionName}</h3>
                <p className="mt-1 text-sm text-clinical-muted">
                  {session.studyArm} · {formatDate(session.startedAt)}
                </p>
                <div className="mt-3"><StatusBadge status={session.status} /></div>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-5">
                <MetricCard label="Progress" value={session.progressText} />
                <MetricCard label="Avg Dice" value={formatMetric(session.avgDice)} />
                <MetricCard label="Avg IoU" value={formatMetric(session.avgIou)} />
                <MetricCard label="Class Acc." value={formatPercent(session.classificationAccuracy)} />
                <MetricCard label="Grade Acc." value={formatPercent(session.gradeAccuracy)} />
                <MetricCard label="Precision" value={formatMetric(session.avgPrecision)} />
                <MetricCard label="Recall" value={formatMetric(session.avgRecall)} />
                <MetricCard label="Avg Grade Error" value={formatMetric(session.avgGradeAbsoluteError)} />
                <MetricCard label="Avg Time/Case" value={session.avgTimePerCaseSeconds ? formatDuration(session.avgTimePerCaseSeconds) : "-"} />
                <MetricCard label="Total Time" value={session.totalSessionTimeSeconds ? formatDuration(session.totalSessionTimeSeconds) : "-"} />
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link to={`/expert/sessions/${session.sessionId}`}><Button>Open Session</Button></Link>
              <Link to={`/expert/sessions/${session.sessionId}`}><Button variant="secondary">View Results</Button></Link>
              <Button
                variant="secondary"
                onClick={() => handleDelete(session.sessionId, session.sessionName)}
                disabled={deleteMutation.isPending}
              >
                Delete Session
              </Button>
            </div>
          </section>
        ))}
      </div>

      {sessionsQuery.data?.length === 0 && <div className="rounded-md border border-clinical-line bg-white p-5 text-sm text-clinical-muted">No sessions yet.</div>}
    </main>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-clinical-panel p-3">
      <p className="text-clinical-muted">{label}</p>
      <p className="font-semibold text-clinical-ink">{value}</p>
    </div>
  );
}
