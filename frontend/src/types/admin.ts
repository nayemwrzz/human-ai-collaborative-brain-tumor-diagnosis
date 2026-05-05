export interface CaseReadiness {
  hasFlair: boolean;
  hasT1ce: boolean;
  hasActiveGroundTruthSegmentation: boolean;
  hasGroundTruthTumorType: boolean;
  hasGroundTruthGrade: boolean;
  isReadyForAssignment: boolean;
  missingItems: string[];
}

export interface AdminCaseFile {
  id: string;
  storageObjectId: string;
  modality: string;
  fileRole: string;
  isRegistered: boolean;
  isPrimary: boolean;
  objectKey: string;
  originalFilename?: string | null;
  fileSizeBytes?: number | null;
  createdAt: string;
  isActiveGroundTruth: boolean;
}

export interface ActiveGroundTruth {
  segmentationVersionId: string;
  storageObjectId: string;
  objectKey: string;
  originalFilename?: string | null;
}

export interface AdminAssignment {
  assignmentId: string;
  caseId: string;
  caseCode: string;
  datasetSource?: string | null;
  expertUserId: string;
  expertName: string;
  expertEmail: string;
  expertRole: "EXPERT" | "AI_POWERED_EXPERT";
  studyArm: string;
  status: string;
  assignedAt: string;
  startedAt?: string | null;
  submittedAt?: string | null;
  dueAt?: string | null;
}

export interface AdminCaseListItem {
  id: string;
  caseCode: string;
  patientAnonymizedId?: string | null;
  datasetSource?: string | null;
  groundTruthTumorType?: string | null;
  groundTruthGrade?: string | null;
  uploadedFileCount: number;
  assignmentCount: number;
  completedAssignmentCount: number;
  status: string;
  createdAt: string;
  readiness: CaseReadiness;
}

export interface AdminCaseDetail extends AdminCaseListItem {
  notes?: string | null;
  files: AdminCaseFile[];
  activeGroundTruth?: ActiveGroundTruth | null;
  assignments: AdminAssignment[];
}

export interface PaginatedAdminCases {
  items: AdminCaseListItem[];
  total: number;
  page: number;
  pageSize: number;
}

export interface PaginatedAdminAssignments {
  items: AdminAssignment[];
  total: number;
  page: number;
  pageSize: number;
}

export interface AdminExpertSessionCase {
  caseId: string;
  caseCode: string;
  assignmentId: string;
  status: string;
  orderIndex: number;
}

export interface AdminExpertSession {
  sessionId: string;
  sessionName: string;
  expertUserId: string;
  expertName: string;
  expertEmail: string;
  expertRole: "EXPERT" | "AI_POWERED_EXPERT";
  studyArm: string;
  sliceStart: number;
  sliceEnd: number;
  sliceIndices: number[];
  startedAt: string;
  totalCases: number;
  submittedCases: number;
  averageDiceScore?: number | null;
  averageIouScore?: number | null;
  averagePrecisionScore?: number | null;
  averageRecallScore?: number | null;
  classificationAccuracy?: number | null;
  gradeAccuracy?: number | null;
  averageGradeAbsoluteError?: number | null;
  totalTimeSeconds?: number | null;
  averageTimePerCaseSeconds?: number | null;
  averageTimePerSliceSeconds?: number | null;
  cases: AdminExpertSessionCase[];
}

export interface PaginatedAdminExpertSessions {
  items: AdminExpertSession[];
  total: number;
  page: number;
  pageSize: number;
}

export interface PatientUploadResponse {
  case: AdminCaseDetail;
  uploadedFiles: AdminCaseFile[];
  skippedFiles: string[];
  activeGroundTruth?: ActiveGroundTruth | null;
  warnings: string[];
}

export interface ExpertUser {
  id: string;
  email: string;
  fullName: string;
  role: "EXPERT" | "AI_POWERED_EXPERT";
}

export interface AdminDashboardSummary {
  totalCases: number;
  casesReadyForAssignment: number;
  casesMissingRequiredFiles: number;
  totalAssignments: number;
  assignmentsPending: number;
  assignmentsInProgress: number;
  assignmentsSubmitted: number;
  assignmentsCompleted: number;
  totalExperts: number;
  totalAiPoweredExperts: number;
  recentCases: AdminCaseListItem[];
  recentAssignments: AdminAssignment[];
}
