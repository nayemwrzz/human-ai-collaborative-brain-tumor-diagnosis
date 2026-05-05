import { apiClient } from "./client";
import type { AssignmentStatusOption, ModalityOption, StudyArmOption, TumorTypeOption, WhoGradeOption } from "../types/lookup";

export async function getTumorTypes(): Promise<TumorTypeOption[]> {
  const response = await apiClient.get<TumorTypeOption[]>("/lookups/tumor-types");
  return response.data;
}

export async function getWhoGrades(): Promise<WhoGradeOption[]> {
  const response = await apiClient.get<WhoGradeOption[]>("/lookups/who-grades");
  return response.data;
}

export async function getModalities(): Promise<ModalityOption[]> {
  const response = await apiClient.get<ModalityOption[]>("/lookups/modalities");
  return response.data;
}

export async function getStudyArms(): Promise<StudyArmOption[]> {
  const response = await apiClient.get<StudyArmOption[]>("/lookups/study-arms");
  return response.data;
}

export async function getAssignmentStatuses(): Promise<AssignmentStatusOption[]> {
  const response = await apiClient.get<AssignmentStatusOption[]>("/lookups/assignment-statuses");
  return response.data;
}
