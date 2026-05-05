export interface PerSliceDice {
  sliceIndex: number;
  diceScore: number;
  bothEmpty: boolean;
  expertPositiveVoxels: number;
  groundTruthPositiveVoxels: number;
}

export interface MetricResult {
  assignmentId: string;
  diceScore?: number | null;
  iouScore?: number | null;
  precisionScore?: number | null;
  recallScore?: number | null;
  volumeDifference?: number | null;
  classificationCorrect?: boolean | null;
  gradeCorrect?: boolean | null;
  gradeAbsoluteError?: number | null;
  totalTimeSeconds?: number | null;
  averageTimePerSliceSeconds?: number | null;
  perSliceDice: PerSliceDice[];
  segmentationMetricId?: string | null;
  diagnosticMetricId?: string | null;
}

export interface ExpertSummary {
  userId: string;
  completedAssignments: number;
  averageDiceScore?: number | null;
  averageIoUScore?: number | null;
  classificationAccuracy?: number | null;
  gradeAccuracy?: number | null;
}
