import type { DetectedNiftiFileType } from "../../utils/detectNiftiFileType";
import { formatFileSize } from "../../utils/formatFileSize";

interface FileDetectionTableProps {
  files: File[];
  detections: DetectedNiftiFileType[];
}

export function FileDetectionTable({ files, detections }: FileDetectionTableProps) {
  if (files.length === 0) {
    return <div className="rounded-md border border-dashed border-clinical-line p-5 text-sm text-clinical-muted">No files selected.</div>;
  }

  return (
    <div className="overflow-hidden rounded-lg border border-clinical-line">
      <div className="grid grid-cols-6 gap-3 bg-clinical-panel px-4 py-3 text-xs font-semibold uppercase tracking-wide text-clinical-muted">
        <span>Filename</span>
        <span>Detected</span>
        <span>Role</span>
        <span>Registered</span>
        <span>Size</span>
        <span>Status</span>
      </div>
      {files.map((file, index) => {
        const detection = detections[index];
        return (
          <div key={`${file.name}-${file.size}`} className="grid grid-cols-1 gap-2 border-t border-clinical-line px-4 py-3 text-sm lg:grid-cols-6">
            <span className="font-semibold text-clinical-ink">{file.name}</span>
            <span>{detection.modality}</span>
            <span>{detection.fileRole}</span>
            <span>{detection.isRegistered ? "Yes" : "No"}</span>
            <span>{formatFileSize(file.size)}</span>
            <span className={detection.validationStatus === "Valid" ? "text-emerald-700" : "text-red-700"}>{detection.validationStatus}</span>
          </div>
        );
      })}
    </div>
  );
}
