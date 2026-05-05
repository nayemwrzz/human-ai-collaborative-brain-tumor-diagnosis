import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { getAdminExpertSessions } from "../../api/adminCasesApi";
import { AssignmentStatusBadge } from "../../components/admin/AssignmentStatusBadge";
import { Button } from "../../components/ui/Button";
import { formatDate, formatDuration } from "../../utils/time";

function percent(value?: number | null): string {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${Math.round(value * 100)}%`;
}

export function AdminSessionsPage() {
  const sessionsQuery = useQuery({ queryKey: ["adminExpertSessions"], queryFn: () => getAdminExpertSessions() });

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">Expert sessions</h2>
          <p className="mt-1 text-sm text-clinical-muted">Saved annotation sessions grouped by expert, case set, slice range, and submitted metrics.</p>
        </div>
        <Link to="/admin/assignments"><Button variant="secondary">View assignments</Button></Link>
      </div>

      {sessionsQuery.isLoading && <div className="rounded-md border border-clinical-line bg-white p-5 text-sm text-clinical-muted">Loading sessions...</div>}
      {sessionsQuery.isError && <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">Could not load expert sessions.</div>}

      <div className="space-y-4">
        {sessionsQuery.data?.items.map((session) => (
          <section key={session.sessionId} className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
            <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-start">
              <div>
                <h3 className="text-lg font-semibold text-clinical-ink">{session.sessionName}</h3>
                <p className="mt-1 text-sm text-clinical-muted">
                  {session.expertName} · {session.studyArm} · slices {(session.sliceIndices?.length ? session.sliceIndices : [session.sliceStart, session.sliceEnd]).join(", ")} · {formatDate(session.startedAt)}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Progress</p>
                  <p className="font-semibold text-clinical-ink">{session.submittedCases}/{session.totalCases}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Avg Dice</p>
                  <p className="font-semibold text-clinical-ink">{session.averageDiceScore?.toFixed(3) ?? "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Avg IoU</p>
                  <p className="font-semibold text-clinical-ink">{session.averageIouScore?.toFixed(3) ?? "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Precision</p>
                  <p className="font-semibold text-clinical-ink">{session.averagePrecisionScore?.toFixed(3) ?? "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Recall</p>
                  <p className="font-semibold text-clinical-ink">{session.averageRecallScore?.toFixed(3) ?? "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Class Acc.</p>
                  <p className="font-semibold text-clinical-ink">{percent(session.classificationAccuracy)}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Grade Acc.</p>
                  <p className="font-semibold text-clinical-ink">{percent(session.gradeAccuracy)}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Avg Grade Error</p>
                  <p className="font-semibold text-clinical-ink">{session.averageGradeAbsoluteError?.toFixed(2) ?? "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Time</p>
                  <p className="font-semibold text-clinical-ink">{session.totalTimeSeconds ? formatDuration(session.totalTimeSeconds) : "-"}</p>
                </div>
                <div className="rounded-md bg-clinical-panel p-3">
                  <p className="text-clinical-muted">Avg Time/Slice</p>
                  <p className="font-semibold text-clinical-ink">{session.averageTimePerSliceSeconds ? formatDuration(session.averageTimePerSliceSeconds) : "-"}</p>
                </div>
              </div>
            </div>

            <div className="mt-4 overflow-hidden rounded-md border border-clinical-line">
              {session.cases.map((item) => (
                <div key={item.assignmentId} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-3 text-sm first:border-t-0 md:grid-cols-[5rem_1fr_10rem_8rem] md:items-center">
                  <span className="text-clinical-muted">#{item.orderIndex}</span>
                  <span className="font-medium text-clinical-ink">{item.caseCode}</span>
                  <AssignmentStatusBadge status={item.status} />
                  <Link className="text-clinical-blue hover:underline" to={`/admin/cases/${item.caseId}`}>View case</Link>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>

      {sessionsQuery.data?.items.length === 0 && <div className="rounded-md border border-clinical-line bg-white p-5 text-sm text-clinical-muted">No expert sessions have been started yet.</div>}
    </main>
  );
}
