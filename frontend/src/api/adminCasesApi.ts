import { apiClient } from "./client";
import type {
  AdminCaseDetail,
  AdminDashboardSummary,
  PaginatedAdminCases,
  PaginatedAdminExpertSessions,
  PatientUploadResponse,
} from "../types/admin";

export interface UploadPatientPayload {
  datasetName: string;
  patientId: string;
  tumorTypeId: number;
  whoGradeId: number;
  notes?: string;
  activeGroundTruthFilename?: string | null;
  duplicateStrategy: "ERROR" | "ADD_MISSING_ONLY";
  files: File[];
}

export async function getAdminDashboard(): Promise<AdminDashboardSummary> {
  const response = await apiClient.get<AdminDashboardSummary>("/admin/dashboard");
  return response.data;
}

export async function getAdminCases(params: Record<string, string | number | boolean | undefined> = {}): Promise<PaginatedAdminCases> {
  const response = await apiClient.get<PaginatedAdminCases>("/admin/cases", { params });
  return response.data;
}

export async function getAdminExpertSessions(params: Record<string, string | number | boolean | undefined> = {}): Promise<PaginatedAdminExpertSessions> {
  const response = await apiClient.get<PaginatedAdminExpertSessions>("/admin/sessions", { params });
  return response.data;
}

export async function uploadPatientCase(payload: UploadPatientPayload): Promise<PatientUploadResponse> {
  const form = new FormData();
  form.append("dataset_name", payload.datasetName);
  form.append("patient_id", payload.patientId);
  form.append("tumor_type_id", String(payload.tumorTypeId));
  form.append("who_grade_id", String(payload.whoGradeId));
  form.append("duplicate_strategy", payload.duplicateStrategy);
  if (payload.notes) {
    form.append("notes", payload.notes);
  }
  if (payload.activeGroundTruthFilename) {
    form.append("active_ground_truth_filename", payload.activeGroundTruthFilename);
  }
  payload.files.forEach((file) => form.append("files", file));
  const response = await apiClient.post<PatientUploadResponse>("/admin/cases/upload-patient", form);
  return response.data;
}

export async function getAdminCase(caseId: string): Promise<AdminCaseDetail> {
  const response = await apiClient.get<AdminCaseDetail>(`/admin/cases/${caseId}`);
  return response.data;
}

export async function deleteAdminCase(caseId: string): Promise<void> {
  await apiClient.delete(`/admin/cases/${caseId}`);
}
