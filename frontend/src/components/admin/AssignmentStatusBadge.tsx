import { clsx } from "clsx";

const statusClass: Record<string, string> = {
  ASSIGNED: "bg-blue-50 text-blue-700",
  IN_PROGRESS: "bg-amber-50 text-amber-700",
  SUBMITTED: "bg-violet-50 text-violet-700",
  APPROVED: "bg-emerald-50 text-emerald-700",
  REJECTED: "bg-red-50 text-red-700",
  CANCELLED: "bg-slate-100 text-slate-600",
};

export function AssignmentStatusBadge({ status }: { status: string }) {
  return (
    <span className={clsx("inline-flex rounded-full px-2.5 py-1 text-xs font-semibold", statusClass[status] ?? "bg-slate-100 text-slate-700")}>
      {status.replace("_", " ")}
    </span>
  );
}
