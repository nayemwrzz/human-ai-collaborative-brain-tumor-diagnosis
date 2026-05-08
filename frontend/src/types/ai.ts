import type { MetricResult } from "./metrics";

export interface AiPrediction {
  predictedLabel?: string | null;
  confidence?: number | null;
  probabilities: Record<string, number>;
  tumorTypeId?: number | null;
  whoGradeId?: number | null;
}

export interface AiSegmentation {
  storageObjectId: string;
  segmentationVersionId: string;
  downloadUrl: string;
  sliceStart: number;
  sliceEnd: number;
  sliceIndices: number[];
}

export interface AiResult {
  aiRunId: string;
  status: "RUNNING" | "COMPLETED" | "FAILED" | string;
  classification?: AiPrediction | null;
  grading?: AiPrediction | null;
  segmentation?: AiSegmentation | null;
  aiMetrics?: MetricResult | null;
  errorMessage?: string | null;
  processingTimeSeconds?: number | null;
}
