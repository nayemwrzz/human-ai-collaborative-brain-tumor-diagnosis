import { apiClient } from "./client";
import type { AdminAssignment, ExpertUser, PaginatedAdminAssignments } from "../types/admin";

export async function getAdminAssignments(params: Record<string, string | number | undefined> = {}): Promise<PaginatedAdminAssignments> {
  const response = await apiClient.get<PaginatedAdminAssignments>("/admin/assignments", { params });
  return response.data;
}

export async function getExpertUsers(): Promise<ExpertUser[]> {
  const response = await apiClient.get<ExpertUser[]>("/admin/users/experts");
  return response.data;
}

export async function createAdminAssignment(payload: {
  case_id: string;
  user_id: string;
  study_arm: string;
  due_at?: string | null;
  notes?: string | null;
}): Promise<AdminAssignment> {
  const response = await apiClient.post<AdminAssignment>("/admin/assignments", payload);
  return response.data;
}

export async function cancelAdminAssignment(assignmentId: string): Promise<AdminAssignment> {
  const response = await apiClient.patch<{ assignment: AdminAssignment }>(`/admin/assignments/${assignmentId}/cancel`);
  return response.data.assignment;
}
