import { ArrowRight, Trash2, Upload } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { deleteAdminCase, getAdminCases } from "../../api/adminCasesApi";
import { CaseReadinessBadge } from "../../components/admin/CaseReadinessBadge";
import { Button } from "../../components/ui/Button";
import { formatDate } from "../../utils/time";

export function AdminCasesPage() {
  const queryClient = useQueryClient();
  const casesQuery = useQuery({ queryKey: ["adminCases"], queryFn: () => getAdminCases() });
  const deleteMutation = useMutation({
    mutationFn: deleteAdminCase,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adminCases"] });
      void queryClient.invalidateQueries({ queryKey: ["adminDashboard"] });
    },
  });

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">MRI cases</h2>
          <p className="mt-1 text-sm text-clinical-muted">Uploaded patient folders and assignment readiness.</p>
        </div>
        <Link to="/admin/cases/new"><Button><Upload className="h-4 w-4" /> Upload Case</Button></Link>
      </div>
      <div className="overflow-hidden rounded-lg border border-clinical-line bg-white shadow-sm">
        <div className="grid grid-cols-11 gap-3 bg-clinical-panel px-4 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted">
          <span>Case</span><span>Dataset</span><span>GT class</span><span>GT grade</span><span>Files</span><span className="col-span-2">Readiness</span><span>Assignments</span><span>Status</span><span className="col-span-2">Actions</span>
        </div>
        {casesQuery.isLoading && <div className="p-5 text-sm text-clinical-muted">Loading cases...</div>}
        {casesQuery.data?.items.map((item) => (
          <div key={item.id} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-4 text-sm lg:grid-cols-11 lg:items-center">
            <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
            <span>{item.datasetSource}</span>
            <span>{item.groundTruthTumorType ?? "-"}</span>
            <span>{item.groundTruthGrade ?? "-"}</span>
            <span>{item.uploadedFileCount}</span>
            <span className="col-span-2"><CaseReadinessBadge readiness={item.readiness} /></span>
            <span>{item.assignmentCount}</span>
            <span>{item.status}</span>
            <Link to={`/admin/cases/${item.id}`} className="text-clinical-blue hover:underline">
              View <ArrowRight className="inline h-4 w-4" />
            </Link>
            <Button
              variant="danger"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (window.confirm(`Delete case ${item.caseCode}? This will hide it from experts and cancel active assignments.`)) {
                  deleteMutation.mutate(item.id);
                }
              }}
            >
              <Trash2 className="h-4 w-4" />
              Delete
            </Button>
          </div>
        ))}
        {casesQuery.data?.items.length === 0 && <div className="p-5 text-sm text-clinical-muted">No uploaded cases yet.</div>}
      </div>
      <p className="mt-3 text-xs text-clinical-muted">Created dates use local browser formatting. Latest case list fetched from PostgreSQL.</p>
    </main>
  );
}
