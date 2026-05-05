import { FileText, ListChecks, ScanSearch, UsersRound } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { deleteAdminCase, getAdminDashboard, getAdminExpertSessions } from "../../api/adminCasesApi";
import { AssignmentStatusBadge } from "../../components/admin/AssignmentStatusBadge";
import { Button } from "../../components/ui/Button";
import { formatDate } from "../../utils/time";

export function AdminDashboardPage() {
  const queryClient = useQueryClient();
  const dashboardQuery = useQuery({ queryKey: ["adminDashboard"], queryFn: getAdminDashboard });
  const sessionsQuery = useQuery({ queryKey: ["adminExpertSessions", "dashboard"], queryFn: () => getAdminExpertSessions({ page_size: 3 }) });
  const summary = dashboardQuery.data;
  const deleteMutation = useMutation({
    mutationFn: deleteAdminCase,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adminDashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["adminCases"] });
    },
  });

  const cards = [
    { label: "Total cases", value: summary?.totalCases ?? 0, icon: ScanSearch },
    { label: "Ready cases", value: summary?.casesReadyForAssignment ?? 0, icon: ListChecks },
    { label: "Total assignments", value: summary?.totalAssignments ?? 0, icon: FileText },
    { label: "Experts", value: (summary?.totalExperts ?? 0) + (summary?.totalAiPoweredExperts ?? 0), icon: UsersRound },
  ];

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">Admin dashboard</h2>
          <p className="mt-1 text-sm text-clinical-muted">Case upload, assignment, and study progress overview.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/admin/cases/new"><Button>Upload Case</Button></Link>
          <Link to="/admin/assignments/new"><Button variant="secondary">Assign Expert</Button></Link>
          <Link to="/admin/sessions"><Button variant="secondary">View Sessions</Button></Link>
        </div>
      </div>

      {dashboardQuery.isError && <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">Could not load admin dashboard.</div>}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <section key={card.label} className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
              <Icon className="h-5 w-5 text-clinical-blue" />
              <p className="mt-4 text-sm font-semibold text-clinical-muted">{card.label}</p>
              <p className="mt-1 text-3xl font-semibold text-clinical-ink">{card.value}</p>
            </section>
          );
        })}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <section className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
          <h3 className="text-lg font-semibold text-clinical-ink">Recently uploaded cases</h3>
          <div className="mt-4 space-y-3">
            {summary?.recentCases.map((item) => (
              <div key={item.id} className="rounded-md border border-clinical-line p-3">
                <div className="flex justify-between gap-3 text-sm">
                  <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
                  <span className="text-clinical-muted">{formatDate(item.createdAt)}</span>
                </div>
                <p className="mt-1 text-sm text-clinical-muted">{item.datasetSource}</p>
                <div className="mt-3 flex gap-2">
                  <Link to={`/admin/cases/${item.id}`}><Button variant="secondary">View</Button></Link>
                  <Button
                    variant="danger"
                    disabled={deleteMutation.isPending}
                    onClick={() => {
                      if (window.confirm(`Delete case ${item.caseCode}? This will hide it from experts and cancel active assignments.`)) {
                        deleteMutation.mutate(item.id);
                      }
                    }}
                  >
                    Delete
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </section>
        <section className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
          <h3 className="text-lg font-semibold text-clinical-ink">Recent assignments</h3>
          <div className="mt-4 space-y-3">
            {summary?.recentAssignments.map((item) => (
              <div key={item.assignmentId} className="rounded-md border border-clinical-line p-3">
                <div className="flex justify-between gap-3 text-sm">
                  <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
                  <AssignmentStatusBadge status={item.status} />
                </div>
                <p className="mt-1 text-sm text-clinical-muted">{item.expertName}</p>
              </div>
            ))}
          </div>
        </section>
        <section className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-lg font-semibold text-clinical-ink">Saved sessions</h3>
            <Link className="text-sm font-semibold text-clinical-blue hover:underline" to="/admin/sessions">View all</Link>
          </div>
          <div className="mt-4 space-y-3">
            {sessionsQuery.data?.items.map((item) => (
              <div key={item.sessionId} className="rounded-md border border-clinical-line p-3">
                <div className="flex justify-between gap-3 text-sm">
                  <span className="font-semibold text-clinical-ink">{item.sessionName}</span>
                  <span className="text-clinical-muted">{item.submittedCases}/{item.totalCases}</span>
                </div>
                <p className="mt-1 text-sm text-clinical-muted">{item.expertName}</p>
                <p className="mt-1 text-xs text-clinical-muted">
                  Avg Dice {item.averageDiceScore?.toFixed(3) ?? "-"} · slices {(item.sliceIndices?.length ? item.sliceIndices : [item.sliceStart, item.sliceEnd]).join(", ")}
                </p>
              </div>
            ))}
            {sessionsQuery.data?.items.length === 0 && <p className="text-sm text-clinical-muted">No saved sessions yet.</p>}
          </div>
        </section>
      </div>
    </main>
  );
}
