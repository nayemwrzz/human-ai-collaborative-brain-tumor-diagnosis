import { apiClient } from "./client";
import type { AiResult } from "../types/ai";
import type { ExpertQueueCase, ExpertSession, ExpertSessionSummary } from "../types/expertSession";

export async function getExpertCaseQueue(): Promise<ExpertQueueCase[]> {
  const response = await apiClient.get<ExpertQueueCase[]>("/expert/case-queue");
  return response.data;
}

export async function startExpertSession(payload: {
  sessionName: string;
  caseIds: string[];
  sliceStart?: number;
  sliceEnd?: number;
  sliceIndices?: number[];
}): Promise<ExpertSession> {
  const response = await apiClient.post<ExpertSession>("/expert/sessions/start", payload);
  return response.data;
}

export async function getExpertSessions(): Promise<ExpertSessionSummary[]> {
  const response = await apiClient.get<ExpertSessionSummary[]>("/expert/sessions");
  return response.data;
}

export async function getExpertSession(sessionId: string): Promise<ExpertSession> {
  const response = await apiClient.get<ExpertSession>(`/expert/sessions/${sessionId}`);
  return response.data;
}

export async function getExpertSessionSummary(sessionId: string): Promise<ExpertSessionSummary> {
  const response = await apiClient.get<ExpertSessionSummary>(`/expert/sessions/${sessionId}/summary`);
  return response.data;
}

export async function finishExpertSession(sessionId: string): Promise<ExpertSessionSummary> {
  const response = await apiClient.post<ExpertSessionSummary>(`/expert/sessions/${sessionId}/finish`);
  return response.data;
}

export async function deleteExpertSession(sessionId: string): Promise<void> {
  await apiClient.delete(`/expert/sessions/${sessionId}`);
}

export async function runAiDiagnosisForSessionCase(payload: {
  sessionId: string;
  caseId: string;
  sliceIndices: number[];
  forceRerun?: boolean;
}): Promise<AiResult> {
  const response = await apiClient.post<AiResult>(
    `/expert/sessions/${payload.sessionId}/cases/${payload.caseId}/run-ai`,
    {
      sliceIndices: payload.sliceIndices,
      forceRerun: payload.forceRerun ?? false,
    },
  );
  return response.data;
}

export async function getAiResultForSessionCase(sessionId: string, caseId: string): Promise<AiResult | null> {
  const response = await apiClient.get<AiResult | null>(`/expert/sessions/${sessionId}/cases/${caseId}/ai-result`);
  return response.data;
}
