import { apiClient } from "./client";
import type { ExpertSummary, MetricResult } from "../types/metrics";

export async function calculateMetrics(assignmentId: string): Promise<MetricResult> {
  const response = await apiClient.post<MetricResult>(`/metrics/calculate/${assignmentId}`);
  return response.data;
}

export async function getExpertSummary(userId: string): Promise<ExpertSummary> {
  const response = await apiClient.get<ExpertSummary>(`/metrics/expert-summary/${userId}`);
  return response.data;
}
