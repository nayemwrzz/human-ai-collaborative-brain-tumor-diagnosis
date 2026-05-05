import { Database, FileArchive, ServerCog, UsersRound } from "lucide-react";

import { getAuthSession } from "../stores/authStore";

const adminPanels = [
  {
    title: "Case Registry",
    value: "PostgreSQL",
    detail: "Structured case metadata, lookup tables, assignments, reviews, and metrics.",
    icon: Database,
  },
  {
    title: "Object Storage",
    value: "MinIO",
    detail: "MRI volumes, segmentation drafts, final masks, and ground-truth objects.",
    icon: FileArchive,
  },
  {
    title: "Access Control",
    value: "Role gated",
    detail: "Experts only see their own assignments and assigned input modalities.",
    icon: UsersRound,
  },
  {
    title: "API Surface",
    value: "FastAPI",
    detail: "Admin case upload and assignment endpoints are exposed through backend routes.",
    icon: ServerCog,
  },
];

export function AdminDashboardPage() {
  const session = getAuthSession();

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-semibold text-clinical-ink">Admin dashboard</h2>
          <p className="mt-1 text-sm text-clinical-muted">
            Signed in as {session?.user.fullName ?? "Admin"}.
          </p>
        </div>
        <div className="text-sm font-semibold text-clinical-teal">ADMIN</div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {adminPanels.map((panel) => {
          const Icon = panel.icon;
          return (
            <section key={panel.title} className="rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
              <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-clinical-panel text-clinical-blue">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">{panel.title}</h3>
              <p className="mt-2 text-xl font-semibold text-clinical-ink">{panel.value}</p>
              <p className="mt-2 text-sm leading-6 text-clinical-muted">{panel.detail}</p>
            </section>
          );
        })}
      </div>

      <section className="mt-6 rounded-lg border border-clinical-line bg-white p-5 shadow-sm">
        <h3 className="text-lg font-semibold text-clinical-ink">Admin routes available</h3>
        <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
          <code className="rounded-md bg-clinical-panel px-3 py-2 text-clinical-ink">POST /admin/cases</code>
          <code className="rounded-md bg-clinical-panel px-3 py-2 text-clinical-ink">POST /admin/cases/:caseId/files</code>
          <code className="rounded-md bg-clinical-panel px-3 py-2 text-clinical-ink">POST /admin/assignments</code>
        </div>
      </section>
    </main>
  );
}
