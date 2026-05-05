import { LogOut, UserRound } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { Button } from "../ui/Button";
import { clearAuthSession, getAuthSession } from "../../stores/authStore";

export function AppShell() {
  const navigate = useNavigate();
  const session = getAuthSession();
  const workspaceTitle = session?.user.role === "ADMIN" ? "Admin Research Workspace" : "Expert Research Workspace";

  function logout(): void {
    clearAuthSession();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen bg-[#eef3f8]">
      <header className="border-b border-clinical-line bg-white">
        <div className="mx-auto flex min-h-16 max-w-7xl flex-col justify-between gap-3 px-6 py-3 lg:flex-row lg:items-center">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-clinical-teal">MRI Helper</p>
            <h1 className="text-lg font-semibold text-clinical-ink">{workspaceTitle}</h1>
          </div>
          {session?.user.role === "ADMIN" && (
            <nav className="flex flex-wrap gap-2 text-sm font-semibold">
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/admin/dashboard">Dashboard</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/admin/cases">Cases</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/admin/cases/new">Upload</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/admin/assignments">Assignments</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/admin/sessions">Sessions</NavLink>
            </nav>
          )}
          {session?.user.role !== "ADMIN" && (
            <nav className="flex flex-wrap gap-2 text-sm font-semibold">
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/expert/dashboard">Dashboard</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/expert/sessions">My Sessions</NavLink>
              <NavLink className="rounded-md px-3 py-2 text-clinical-muted hover:bg-slate-100" to="/expert/case-queue">Case Queue</NavLink>
            </nav>
          )}
          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 text-sm text-clinical-muted sm:flex">
              <UserRound className="h-4 w-4" />
              <span>{session?.user.fullName}</span>
            </div>
            <Button variant="secondary" onClick={logout}>
              <LogOut className="h-4 w-4" />
              Logout
            </Button>
          </div>
        </div>
      </header>
      <Outlet />
    </div>
  );
}
