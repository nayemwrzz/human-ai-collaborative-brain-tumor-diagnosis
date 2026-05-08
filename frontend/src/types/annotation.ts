import type { PerSliceDice } from "./metrics";

export type SegmentationTool = "BRUSH" | "ERASER" | "HAND";
export type TumorClass = "Glioma" | "Meningioma" | "Pituitary" | "Other";
export type WhoGrade = "Grade 2" | "Grade 3" | "Grade 4";

export interface InteractionCounts {
  brushDrawCount: number;
  eraseCount: number;
  undoCount: number;
  redoCount: number;
  saveCount: number;
  sliceNavigationCount: number;
}

export interface AnnotationStartResponse {
  assignmentId: string;
  sessionId: string;
  startedAt: string;
  draftSegmentationObjectKey?: string | null;
}

export interface AnnotationDraftRequest {
  assignmentId: string;
  caseId: string;
  userId: string;
  segmentationObjectKey?: string | null;
  maskExists: boolean;
  interactionCounts: InteractionCounts;
}

export interface AnnotationDraftResponse {
  assignmentId: string;
  sessionId: string;
  savedAt: string;
  draftSegmentationObjectKey: string;
  segmentationVersionId: string;
}

export interface AnnotationSubmitRequest {
  assignmentId: string;
  caseId: string;
  userId: string;
  finalSegmentationFile?: string | null;
  segmentationObjectKey?: string | null;
  selectedTumorClass: TumorClass;
  selectedWhoGrade: WhoGrade;
  startedAt: string;
  submittedAt: string;
  totalTimeSeconds: number;
  interactionCounts: InteractionCounts;
  notes?: string | null;
}

export interface AnnotationSubmitResponse {
  assignmentId: string;
  caseId: string;
  status: "SUBMITTED";
  submittedAt: string;
  finalSegmentationObjectKey: string;
  segmentationVersionId: string;
  diagnosticReviewId: string;
  metrics?: {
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
  } | null;
}
