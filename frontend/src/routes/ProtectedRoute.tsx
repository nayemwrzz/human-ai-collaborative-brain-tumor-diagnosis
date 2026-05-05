import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";

import { getAuthSession } from "../stores/authStore";
import type { UserRole } from "../types/auth";

interface ProtectedRouteProps {
  children: ReactNode;
  allowedRoles: UserRole[];
}

export function ProtectedRoute({ children, allowedRoles }: ProtectedRouteProps) {
  const session = getAuthSession();

  if (!session) {
    return <Navigate to="/login" replace />;
  }

  if (!allowedRoles.includes(session.user.role)) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
}
