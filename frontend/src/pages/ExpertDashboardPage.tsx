import { ArrowRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { getExpertAssignments } from "../api/assignmentApi";
import { Button } from "../components/ui/Button";
import { StatusBadge } from "../components/ui/StatusBadge";
import { formatDate } from "../utils/time";

export function ExpertDashboardPage() {
  const navigate = useNavigate();
  const assignmentsQuery = useQuery({
    queryKey: ["expertAssignments"],
    queryFn: getExpertAssignments,
  });

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">MRI scan assignments</h2>
          <p className="mt-1 text-sm text-clinical-muted">Expert-only workflow with no AI outputs shown.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => navigate("/expert/case-queue")}>Start New Session</Button>
          <Button variant="secondary" onClick={() => navigate("/expert/sessions")}>My Sessions</Button>
          <Button variant="secondary" onClick={() => navigate("/expert/case-queue")}>Available Cases</Button>
        </div>
      </div>

      <div className="overflow-hidden rounded-lg border border-clinical-line bg-white shadow-sm">
        <div className="grid grid-cols-7 gap-4 border-b border-clinical-line bg-clinical-panel px-5 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted">
          <span>Assignment</span>
          <span>Case</span>
          <span>Patient</span>
          <span>Status</span>
          <span>Assigned</span>
          <span>Modalities</span>
          <span className="text-right">Action</span>
        </div>

        {assignmentsQuery.isLoading && <div className="p-5 text-sm text-clinical-muted">Loading assignments...</div>}
        {assignmentsQuery.isError && (
          <div className="p-5 text-sm text-red-700">Could not load assignments. Is the backend running?</div>
        )}
        {assignmentsQuery.data?.map((assignment) => (
          <div
            key={assignment.assignmentId}
            className="grid grid-cols-1 gap-3 border-b border-clinical-line px-5 py-4 text-sm last:border-b-0 lg:grid-cols-7 lg:items-center lg:gap-4"
          >
            <span className="font-semibold text-clinical-ink">{assignment.assignmentId}</span>
            <span>{assignment.caseId}</span>
            <span>{assignment.anonymizedPatientId}</span>
            <StatusBadge status={assignment.status} />
            <span className="text-clinical-muted">{formatDate(assignment.assignedDate)}</span>
            <span>{assignment.availableModalities.join(", ")}</span>
            <div className="lg:text-right">
              <Button
                variant={assignment.status === "ASSIGNED" ? "primary" : "secondary"}
                onClick={() => navigate(`/expert/annotation/${assignment.assignmentId}`)}
                disabled={assignment.status === "COMPLETED"}
              >
                {assignment.status === "ASSIGNED" ? "Start Segmenting" : "Continue"}
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </div>
        ))}
      </div>
    </main>
  );
}
