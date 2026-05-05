import { FormEvent, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { createAdminAssignment, getExpertUsers } from "../../api/adminAssignmentsApi";
import { getAdminCases } from "../../api/adminCasesApi";
import { ExpertSelector } from "../../components/admin/ExpertSelector";
import { Button } from "../../components/ui/Button";

export function AdminAssignmentCreatePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [caseId, setCaseId] = useState(searchParams.get("caseId") ?? "");
  const [expertId, setExpertId] = useState("");
  const [studyArm, setStudyArm] = useState("MANUAL_ONLY");
  const [dueAt, setDueAt] = useState("");
  const [notes, setNotes] = useState("");

  const casesQuery = useQuery({ queryKey: ["adminCasesReady"], queryFn: () => getAdminCases({ ready_for_assignment: true }) });
  const expertsQuery = useQuery({ queryKey: ["expertUsers"], queryFn: getExpertUsers });
  const selectedExpert = useMemo(() => expertsQuery.data?.find((expert) => expert.id === expertId), [expertId, expertsQuery.data]);

  useEffect(() => {
    if (selectedExpert?.role === "AI_POWERED_EXPERT") {
      setStudyArm("AI_ASSISTED");
    } else if (selectedExpert?.role === "EXPERT") {
      setStudyArm("MANUAL_ONLY");
    }
  }, [selectedExpert]);

  const mutation = useMutation({
    mutationFn: createAdminAssignment,
    onSuccess: () => navigate("/admin/assignments", { replace: true }),
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    mutation.mutate({
      case_id: caseId,
      user_id: expertId,
      study_arm: studyArm,
      due_at: dueAt ? new Date(dueAt).toISOString() : null,
      notes,
    });
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-8">
      <h2 className="text-2xl font-semibold text-clinical-ink">Assign case to expert</h2>
      <form className="mt-6 space-y-5 rounded-lg border border-clinical-line bg-white p-5 shadow-sm" onSubmit={handleSubmit}>
        <label className="block text-sm font-semibold text-clinical-ink">Case
          <select className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={caseId} onChange={(event) => setCaseId(event.target.value)} required>
            <option value="">Select case</option>
            {casesQuery.data?.items.map((item) => <option key={item.id} value={item.id}>{item.caseCode} ({item.datasetSource})</option>)}
          </select>
        </label>
        <label className="block text-sm font-semibold text-clinical-ink">Expert
          <div className="mt-2"><ExpertSelector experts={expertsQuery.data ?? []} value={expertId} onChange={setExpertId} /></div>
        </label>
        <label className="block text-sm font-semibold text-clinical-ink">Study arm
          <select className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={studyArm} onChange={(event) => setStudyArm(event.target.value)} required>
            <option value="MANUAL_ONLY">MANUAL_ONLY</option>
            <option value="AI_ASSISTED">AI_ASSISTED</option>
          </select>
        </label>
        <label className="block text-sm font-semibold text-clinical-ink">Due date
          <input className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} />
        </label>
        <label className="block text-sm font-semibold text-clinical-ink">Notes
          <textarea className="mt-2 min-h-20 w-full rounded-md border border-clinical-line px-3 py-2" value={notes} onChange={(event) => setNotes(event.target.value)} />
        </label>
        {mutation.isError && <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">Assignment failed. Confirm the case is ready and the study arm matches the expert role.</p>}
        <div className="flex gap-2">
          <Button type="submit" disabled={mutation.isPending}>{mutation.isPending ? "Assigning..." : "Create assignment"}</Button>
          <Link to="/admin/cases"><Button type="button" variant="secondary">Cancel</Button></Link>
        </div>
      </form>
    </main>
  );
}
