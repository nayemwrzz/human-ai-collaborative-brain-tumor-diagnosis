import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { cancelAdminAssignment, getAdminAssignments } from "../../api/adminAssignmentsApi";
import { AssignmentStatusBadge } from "../../components/admin/AssignmentStatusBadge";
import { Button } from "../../components/ui/Button";
import { formatDate } from "../../utils/time";

export function AdminAssignmentsPage() {
  const queryClient = useQueryClient();
  const assignmentsQuery = useQuery({ queryKey: ["adminAssignments"], queryFn: () => getAdminAssignments() });
  const cancelMutation = useMutation({
    mutationFn: cancelAdminAssignment,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["adminAssignments"] }),
  });

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">Assignments</h2>
          <p className="mt-1 text-sm text-clinical-muted">Track expert assignment status across cases.</p>
        </div>
        <Link to="/admin/assignments/new"><Button>Create Assignment</Button></Link>
      </div>
      <div className="overflow-hidden rounded-lg border border-clinical-line bg-white shadow-sm">
        <div className="grid grid-cols-9 gap-3 bg-clinical-panel px-4 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted">
          <span>Case</span><span>Expert</span><span>Role</span><span>Study arm</span><span>Status</span><span>Assigned</span><span>Started</span><span>Submitted</span><span>Actions</span>
        </div>
        {assignmentsQuery.data?.items.map((assignment) => (
          <div key={assignment.assignmentId} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-3 text-sm lg:grid-cols-9 lg:items-center">
            <span className="font-semibold text-clinical-ink">{assignment.caseCode}</span>
            <span>{assignment.expertName}</span>
            <span>{assignment.expertRole}</span>
            <span>{assignment.studyArm}</span>
            <AssignmentStatusBadge status={assignment.status} />
            <span>{formatDate(assignment.assignedAt)}</span>
            <span>{assignment.startedAt ? formatDate(assignment.startedAt) : "-"}</span>
            <span>{assignment.submittedAt ? formatDate(assignment.submittedAt) : "-"}</span>
            <Button variant="secondary" disabled={assignment.status === "CANCELLED"} onClick={() => cancelMutation.mutate(assignment.assignmentId)}>Cancel</Button>
          </div>
        ))}
        {assignmentsQuery.data?.items.length === 0 && <div className="p-5 text-sm text-clinical-muted">No assignments yet.</div>}
      </div>
    </main>
  );
}
