import { apiClient } from "./client";
import type { AnnotationDraftResponse, AnnotationStartResponse, AnnotationSubmitResponse } from "../types/annotation";

export async function startAnnotation(assignmentId: string): Promise<AnnotationStartResponse> {
  const response = await apiClient.post<AnnotationStartResponse>(`/expert/assignments/${assignmentId}/start`);
  return response.data;
}

export async function saveSegmentationDraft(
  assignmentId: string,
  payload: FormData,
): Promise<AnnotationDraftResponse> {
  const response = await apiClient.post<AnnotationDraftResponse>(
    `/expert/assignments/${assignmentId}/save-draft`,
    payload,
  );
  return response.data;
}

export async function submitSegmentation(
  assignmentId: string,
  payload: FormData,
): Promise<AnnotationSubmitResponse> {
  const response = await apiClient.post<AnnotationSubmitResponse>(
    `/expert/assignments/${assignmentId}/submit`,
    payload,
  );
  return response.data;
}
