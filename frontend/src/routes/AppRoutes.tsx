import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "../components/layout/AppShell";
import { AdminAssignmentCreatePage } from "../pages/admin/AdminAssignmentCreatePage";
import { AdminAssignmentsPage } from "../pages/admin/AdminAssignmentsPage";
import { AdminCaseDetailPage } from "../pages/admin/AdminCaseDetailPage";
import { AdminCaseUploadPage } from "../pages/admin/AdminCaseUploadPage";
import { AdminCasesPage } from "../pages/admin/AdminCasesPage";
import { AdminDashboardPage } from "../pages/admin/AdminDashboardPage";
import { AdminSessionsPage } from "../pages/admin/AdminSessionsPage";
import { ExpertAnnotationPage } from "../pages/ExpertAnnotationPage";
import { ExpertCaseQueuePage } from "../pages/ExpertCaseQueuePage";
import { ExpertDashboardPage } from "../pages/ExpertDashboardPage";
import { ExpertSessionDetailPage } from "../pages/ExpertSessionDetailPage";
import { ExpertSessionsPage } from "../pages/ExpertSessionsPage";
import { LoginPage } from "../pages/LoginPage";
import { ProtectedRoute } from "./ProtectedRoute";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <ProtectedRoute allowedRoles={["EXPERT", "AI_POWERED_EXPERT"]}>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route path="/expert/dashboard" element={<ExpertDashboardPage />} />
        <Route path="/expert/sessions" element={<ExpertSessionsPage />} />
        <Route path="/expert/sessions/:sessionId" element={<ExpertSessionDetailPage />} />
        <Route path="/expert/case-queue" element={<ExpertCaseQueuePage />} />
        <Route path="/expert/annotation/:assignmentId" element={<ExpertAnnotationPage />} />
      </Route>
      <Route
        element={
          <ProtectedRoute allowedRoles={["ADMIN"]}>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route path="/admin/dashboard" element={<AdminDashboardPage />} />
        <Route path="/admin/cases" element={<AdminCasesPage />} />
        <Route path="/admin/cases/new" element={<AdminCaseUploadPage />} />
        <Route path="/admin/cases/:caseId" element={<AdminCaseDetailPage />} />
        <Route path="/admin/assignments" element={<AdminAssignmentsPage />} />
        <Route path="/admin/assignments/new" element={<AdminAssignmentCreatePage />} />
        <Route path="/admin/sessions" element={<AdminSessionsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}
