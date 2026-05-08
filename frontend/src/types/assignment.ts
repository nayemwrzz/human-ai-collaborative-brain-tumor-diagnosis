import type { PerSliceDice } from "./metrics";
import type { AiResult } from "./ai";

export type AssignmentStatus = "ASSIGNED" | "IN_PROGRESS" | "SUBMITTED" | "COMPLETED" | "APPROVED" | "REJECTED" | "CANCELLED" | "NOT_STARTED" | "PARTIALLY_SUBMITTED";
export type Modality = "FLAIR" | "T1CE";

export interface CaseFile {
  fileId: string;
  modality: Modality | "SEGMENTATION_GT" | "OTHER";
  objectKey: string;
  fileName: string;
  downloadUrl?: string | null;
}

export interface CaseInfo {
  caseId: string;
  anonymizedPatientId: string;
  datasetSource?: string | null;
  ageRange?: string | null;
  sex: "F" | "M" | "Unknown";
  notes?: string | null;
}

export interface Assignment {
  assignmentId: string;
  caseId: string;
  expertUserId: string;
  anonymizedPatientId: string;
  status: AssignmentStatus;
  assignedDate: string;
  availableModalities: Modality[];
  files: CaseFile[];
  caseInfo: CaseInfo;
  draftSegmentationObjectKey?: string | null;
  draftSegmentationFileId?: string | null;
  draftSegmentationDownloadUrl?: string | null;
  finalSegmentationObjectKey?: string | null;
  finalSegmentationFileId?: string | null;
  finalSegmentationDownloadUrl?: string | null;
  startedAt?: string | null;
  submittedAt?: string | null;
  expertSessionId?: string | null;
  expertSessionName?: string | null;
  annotationSliceStart: number;
  annotationSliceEnd: number;
  annotationSliceIndices: number[];
  readOnly: boolean;
  expertFinalTumorTypeId?: number | null;
  expertFinalGradeId?: number | null;
  expertNotes?: string | null;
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
  aiResult?: AiResult | null;
}
