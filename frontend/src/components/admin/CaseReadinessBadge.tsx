import { clsx } from "clsx";

import type { CaseReadiness } from "../../types/admin";

export function CaseReadinessBadge({ readiness }: { readiness: CaseReadiness }) {
  return (
    <span
      className={clsx(
        "inline-flex rounded-full px-2.5 py-1 text-xs font-semibold",
        readiness.isReadyForAssignment ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700",
      )}
      title={readiness.missingItems.join(", ")}
    >
      {readiness.isReadyForAssignment ? "Ready for assignment" : readiness.missingItems[0] ?? "Incomplete"}
    </span>
  );
}
