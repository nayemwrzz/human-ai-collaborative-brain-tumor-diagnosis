import { Plus } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { getAdminCase } from "../../api/adminCasesApi";
import { AssignmentStatusBadge } from "../../components/admin/AssignmentStatusBadge";
import { CaseReadinessBadge } from "../../components/admin/CaseReadinessBadge";
import { Button } from "../../components/ui/Button";
import { formatFileSize } from "../../utils/formatFileSize";
import { formatDate } from "../../utils/time";

export function AdminCaseDetailPage() {
  const { caseId } = useParams();
  const caseQuery = useQuery({
    queryKey: ["adminCase", caseId],
    queryFn: () => getAdminCase(caseId ?? ""),
    enabled: Boolean(caseId),
  });
  const item = caseQuery.data;

  if (caseQuery.isLoading) {
    return <main className="mx-auto max-w-7xl px-6 py-8 text-sm text-clinical-muted">Loading case...</main>;
  }
  if (!item) {
    return <main className="mx-auto max-w-7xl px-6 py-8 text-sm text-red-700">Case not found.</main>;
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">{item.caseCode}</h2>
          <p className="mt-1 text-sm text-clinical-muted">{item.datasetSource} / {item.patientAnonymizedId}</p>
        </div>
        <div className="flex gap-2">
          <Link to={`/admin/assignments/new?caseId=${item.id}`}><Button disabled={!item.readiness.isReadyForAssignment}><Plus className="h-4 w-4" /> Assign Expert</Button></Link>
          <Link to="/admin/cases/new"><Button variant="secondary">Upload more files</Button></Link>
        </div>
      </div>

      <section className="grid gap-4 md:grid-cols-4">
        <div className="rounded-lg border border-clinical-line bg-white p-4"><p className="text-xs font-semibold text-clinical-muted">Tumor type</p><p className="mt-1 font-semibold">{item.groundTruthTumorType ?? "-"}</p></div>
        <div className="rounded-lg border border-clinical-line bg-white p-4"><p className="text-xs font-semibold text-clinical-muted">WHO grade</p><p className="mt-1 font-semibold">{item.groundTruthGrade ?? "-"}</p></div>
        <div className="rounded-lg border border-clinical-line bg-white p-4"><p className="text-xs font-semibold text-clinical-muted">Status</p><p className="mt-1 font-semibold">{item.status}</p></div>
        <div className="rounded-lg border border-clinical-line bg-white p-4"><p className="text-xs font-semibold text-clinical-muted">Readiness</p><div className="mt-2"><CaseReadinessBadge readiness={item.readiness} /></div></div>
      </section>

      <section className="mt-6 rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
        <h3 className="text-lg font-semibold text-clinical-ink">Uploaded files</h3>
        <div className="mt-4 overflow-hidden rounded-lg border border-clinical-line">
          {item.files.map((file) => (
            <div key={file.id} className="grid grid-cols-1 gap-2 border-b border-clinical-line px-4 py-3 text-sm last:border-b-0 lg:grid-cols-6">
              <span className="font-semibold text-clinical-ink">{file.originalFilename}</span>
              <span>{file.modality}</span>
              <span>{file.fileRole}</span>
              <span>{file.isRegistered ? "Registered" : "Native"}</span>
              <span>{file.fileSizeBytes ? formatFileSize(file.fileSizeBytes) : "-"}</span>
              <span className={file.isActiveGroundTruth ? "font-semibold text-emerald-700" : "text-clinical-muted"}>{file.isActiveGroundTruth ? "Active GT" : file.objectKey}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="mt-6 rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
        <h3 className="text-lg font-semibold text-clinical-ink">Assignments</h3>
        <div className="mt-4 space-y-3">
          {item.assignments.map((assignment) => (
            <div key={assignment.assignmentId} className="grid gap-2 rounded-md border border-clinical-line p-3 text-sm lg:grid-cols-5 lg:items-center">
              <span className="font-semibold text-clinical-ink">{assignment.expertName}</span>
              <span>{assignment.expertRole}</span>
              <span>{assignment.studyArm}</span>
              <AssignmentStatusBadge status={assignment.status} />
              <span className="text-clinical-muted">{formatDate(assignment.assignedAt)}</span>
            </div>
          ))}
          {item.assignments.length === 0 && <p className="text-sm text-clinical-muted">No assignments yet.</p>}
        </div>
      </section>
    </main>
  );
}
