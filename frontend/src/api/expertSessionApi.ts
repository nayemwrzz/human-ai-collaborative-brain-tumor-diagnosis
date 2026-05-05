import { apiClient } from "./client";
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
