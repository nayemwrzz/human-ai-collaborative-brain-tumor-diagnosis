import { FormEvent, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { getExpertCaseQueue, startExpertSession } from "../api/expertSessionApi";
import { Button } from "../components/ui/Button";

const DEFAULT_SLICE_INDICES = [55, 60, 65, 70, 75, 80, 85, 90, 95, 100];

export function ExpertCaseQueuePage() {
  const navigate = useNavigate();
  const [sessionName, setSessionName] = useState("Manual Expert Trial 01");
  const [selectedCaseIds, setSelectedCaseIds] = useState<string[]>([]);
  const queueQuery = useQuery({ queryKey: ["expertCaseQueue"], queryFn: getExpertCaseQueue });
  const selectedCount = selectedCaseIds.length;
  const startMutation = useMutation({
    mutationFn: startExpertSession,
    onSuccess: (session) => {
      const first = session.cases[0];
      if (first) {
        navigate(`/expert/annotation/${first.assignmentId}`);
      }
    },
  });

  const cases = useMemo(
    () =>
      [...(queueQuery.data ?? [])].sort((left, right) =>
        left.caseCode.localeCompare(right.caseCode, undefined, { numeric: true, sensitivity: "base" }),
      ),
    [queueQuery.data],
  );

  function toggleCase(caseId: string): void {
    setSelectedCaseIds((current) =>
      current.includes(caseId) ? current.filter((value) => value !== caseId) : [...current, caseId],
    );
  }

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    startMutation.mutate({
      sessionName,
      caseIds: selectedCaseIds,
      sliceStart: DEFAULT_SLICE_INDICES[0],
      sliceEnd: DEFAULT_SLICE_INDICES[DEFAULT_SLICE_INDICES.length - 1],
      sliceIndices: DEFAULT_SLICE_INDICES,
    });
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6">
        <h2 className="text-2xl font-semibold text-clinical-ink">Available case queue</h2>
        <p className="mt-1 text-sm text-clinical-muted">
          Select ready cases and start a named annotation session for slices {DEFAULT_SLICE_INDICES.join(", ")}.
        </p>
      </div>

      <form className="mb-6 rounded-lg border border-clinical-line bg-white p-5 shadow-sm" onSubmit={submit}>
        <label className="block max-w-xl text-sm font-semibold text-clinical-ink">
          Session name
          <input
            className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3 outline-none focus:border-clinical-blue focus:ring-2 focus:ring-blue-100"
            value={sessionName}
            onChange={(event) => setSessionName(event.target.value)}
            required
          />
        </label>
        <div className="mt-4 flex items-center gap-3">
          <Button type="submit" disabled={selectedCount === 0 || startMutation.isPending}>
            {startMutation.isPending ? "Starting..." : `Start session (${selectedCount})`}
          </Button>
          {startMutation.isError && (
            <span className="text-sm text-red-700">A session with this name already exists. Please choose a different name.</span>
          )}
        </div>
      </form>

      <div className="overflow-hidden rounded-lg border border-clinical-line bg-white shadow-sm">
        <div className="grid grid-cols-6 gap-4 border-b border-clinical-line bg-clinical-panel px-5 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted">
          <span>Select</span>
          <span>Case</span>
          <span>Dataset</span>
          <span>Modalities</span>
          <span>Readiness</span>
          <span>Expert status</span>
        </div>
        {queueQuery.isLoading && <div className="p-5 text-sm text-clinical-muted">Loading queue...</div>}
        {cases.map((item) => (
          <label key={item.caseId} className="grid cursor-pointer grid-cols-1 gap-3 border-b border-clinical-line px-5 py-4 text-sm last:border-b-0 lg:grid-cols-6 lg:items-center">
            <input
              type="checkbox"
              checked={selectedCaseIds.includes(item.caseId)}
              onChange={() => toggleCase(item.caseId)}
            />
            <span className="font-semibold text-clinical-ink">{item.caseCode}</span>
            <span>{item.datasetSource ?? "-"}</span>
            <span>{item.availableModalities.join(", ")}</span>
            <span className="text-emerald-700">Ready</span>
            <span>{item.alreadyCompletedByExpert ? "Completed before" : "Not completed"}</span>
          </label>
        ))}
        {cases.length === 0 && !queueQuery.isLoading && <div className="p-5 text-sm text-clinical-muted">No ready cases are available.</div>}
      </div>
    </main>
  );
}
