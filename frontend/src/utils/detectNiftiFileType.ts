export interface DetectedNiftiFileType {
  filename: string;
  modality: string;
  fileRole: string;
  isRegistered: boolean;
  isGroundTruthCandidate: boolean;
  validationStatus: "Valid" | "Invalid";
}

const fileMap: Record<string, Omit<DetectedNiftiFileType, "filename" | "validationStatus">> = {
  "brain_flair.nii.gz": { modality: "FLAIR", fileRole: "INPUT", isRegistered: false, isGroundTruthCandidate: false },
  "brain_fl_ants.nii.gz": { modality: "FLAIR", fileRole: "INPUT", isRegistered: true, isGroundTruthCandidate: false },
  "brain_t1.nii.gz": { modality: "T1", fileRole: "INPUT", isRegistered: false, isGroundTruthCandidate: false },
  "brain_t1_ants.nii.gz": { modality: "T1", fileRole: "INPUT", isRegistered: true, isGroundTruthCandidate: false },
  "brain_t1ce.nii.gz": { modality: "T1CE", fileRole: "INPUT", isRegistered: false, isGroundTruthCandidate: false },
  "brain_t1ce_ants.nii.gz": { modality: "T1CE", fileRole: "INPUT", isRegistered: true, isGroundTruthCandidate: false },
  "brain_t2.nii.gz": { modality: "T2", fileRole: "INPUT", isRegistered: false, isGroundTruthCandidate: false },
  "brain_t2_ants.nii.gz": { modality: "T2", fileRole: "INPUT", isRegistered: true, isGroundTruthCandidate: false },
  "rtumorseg_manual_correction.nii.gz": {
    modality: "SEG_GT",
    fileRole: "GROUND_TRUTH",
    isRegistered: false,
    isGroundTruthCandidate: true,
  },
  "tumorseg_fets.nii.gz": {
    modality: "SEG_GT",
    fileRole: "GROUND_TRUTH",
    isRegistered: false,
    isGroundTruthCandidate: true,
  },
  "tumorseg_manual_correction.nii.gz": {
    modality: "SEG_GT",
    fileRole: "GROUND_TRUTH",
    isRegistered: false,
    isGroundTruthCandidate: true,
  },
};

const groundTruthPriority = [
  "tumorseg_manual_correction.nii.gz",
  "rtumorseg_manual_correction.nii.gz",
  "tumorseg_fets.nii.gz",
];

export function isNiftiFilename(filename: string): boolean {
  const lowered = filename.toLowerCase();
  return lowered.endsWith(".nii") || lowered.endsWith(".nii.gz");
}

export function detectNiftiFileType(file: File): DetectedNiftiFileType {
  const lowered = file.name.toLowerCase();
  if (!isNiftiFilename(file.name)) {
    return {
      filename: file.name,
      modality: "OTHER",
      fileRole: "INVALID",
      isRegistered: false,
      isGroundTruthCandidate: false,
      validationStatus: "Invalid",
    };
  }

  return {
    filename: file.name,
    ...(fileMap[lowered] ?? {
      modality: "OTHER",
      fileRole: "UNKNOWN",
      isRegistered: false,
      isGroundTruthCandidate: false,
    }),
    validationStatus: "Valid",
  };
}

export function chooseDefaultGroundTruthFilename(files: File[]): string | null {
  const names = new Map(files.map((file) => [file.name.toLowerCase(), file.name]));
  for (const candidate of groundTruthPriority) {
    const filename = names.get(candidate);
    if (filename) {
      return filename;
    }
  }
  return null;
}
