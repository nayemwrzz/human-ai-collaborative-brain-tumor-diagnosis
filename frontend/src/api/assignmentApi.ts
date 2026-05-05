import { apiClient } from "./client";
import type { Assignment } from "../types/assignment";

export async function getExpertAssignments(): Promise<Assignment[]> {
  const response = await apiClient.get<Assignment[]>("/expert/assignments");
  return response.data;
}

export async function getExpertAssignment(assignmentId: string): Promise<Assignment> {
  const response = await apiClient.get<Assignment>(`/expert/assignments/${assignmentId}`);
  return response.data;
}
