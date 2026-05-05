import type { UserRole } from "../types/auth";

export function getRoleLandingPath(role: UserRole): string {
  if (role === "ADMIN") {
    return "/admin/dashboard";
  }

  return "/expert/dashboard";
}
