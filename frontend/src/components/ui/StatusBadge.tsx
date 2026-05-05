import { clsx } from "clsx";

import type { AssignmentStatus } from "../../types/assignment";

const statusClass: Record<AssignmentStatus, string> = {
  NOT_STARTED: "bg-slate-100 text-slate-700 ring-slate-300",
  ASSIGNED: "bg-blue-50 text-blue-700 ring-blue-200",
  IN_PROGRESS: "bg-amber-50 text-amber-700 ring-amber-200",
  PARTIALLY_SUBMITTED: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  SUBMITTED: "bg-teal-50 text-teal-700 ring-teal-200",
  APPROVED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  REJECTED: "bg-red-50 text-red-700 ring-red-200",
  CANCELLED: "bg-slate-100 text-slate-700 ring-slate-300",
  COMPLETED: "bg-slate-100 text-slate-700 ring-slate-300",
};

export function StatusBadge({ status }: { status: AssignmentStatus }) {
  return (
    <span className={clsx("rounded-full px-2.5 py-1 text-xs font-semibold ring-1", statusClass[status])}>
      {status.replace("_", " ")}
    </span>
  );
}
