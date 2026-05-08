import type { AssignmentStatus } from "./assignment";

export interface ExpertQueueCase {
  caseId: string;
  caseCode: string;
  patientAnonymizedId?: string | null;
  datasetSource?: string | null;
  availableModalities: string[];
  isReadyForAnnotation: boolean;
  alreadyCompletedByExpert: boolean;
}

export interface ExpertSessionCase {
  caseId: string;
  caseCode: string;
  assignmentId: string;
  status: AssignmentStatus;
  orderIndex: number;
  readOnly: boolean;
  totalTimeSeconds?: number | null;
  averageTimePerSliceSeconds?: number | null;
  diceScore?: number | null;
  iouScore?: number | null;
  precisionScore?: number | null;
  recallScore?: number | null;
  classificationCorrect?: boolean | null;
  gradeCorrect?: boolean | null;
  gradeAbsoluteError?: number | null;
  aiDiceScore?: number | null;
  reviewedDiceScore?: number | null;
  diceImprovement?: number | null;
  aiIouScore?: number | null;
  reviewedIouScore?: number | null;
  iouImprovement?: number | null;
  aiClassificationCorrect?: boolean | null;
  aiGradeCorrect?: boolean | null;
}

export interface ExpertSessionSummary {
  sessionId: string;
  sessionName: string;
  expertId: string;
  studyArm: string;
  status: AssignmentStatus;
  totalCases: number;
  submittedCases: number;
  progressText: string;
  avgDice?: number | null;
  avgIou?: number | null;
  avgPrecision?: number | null;
  avgRecall?: number | null;
  classificationAccuracy?: number | null;
  gradeAccuracy?: number | null;
  avgGradeAbsoluteError?: number | null;
  totalSessionTimeSeconds?: number | null;
  avgTimePerCaseSeconds?: number | null;
  avgTimePerSliceSeconds?: number | null;
  avgAiDice?: number | null;
  avgReviewedDice?: number | null;
  avgDiceImprovement?: number | null;
  avgAiIou?: number | null;
  avgReviewedIou?: number | null;
  avgIouImprovement?: number | null;
  aiClassificationAccuracy?: number | null;
  aiGradeAccuracy?: number | null;
  startedAt: string;
}

export interface ExpertSession {
  sessionId: string;
  sessionName: string;
  studyArm: string;
  sliceStart: number;
  sliceEnd: number;
  sliceIndices: number[];
  startedAt: string;
  cases: ExpertSessionCase[];
  summary?: ExpertSessionSummary;
}
