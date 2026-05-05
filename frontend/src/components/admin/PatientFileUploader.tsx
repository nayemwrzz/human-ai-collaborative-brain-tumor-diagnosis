import { UploadCloud } from "lucide-react";
import { ChangeEvent, DragEvent } from "react";

interface PatientFileUploaderProps {
  files: File[];
  onFilesChange: (files: File[]) => void;
}

export function PatientFileUploader({ files, onFilesChange }: PatientFileUploaderProps) {
  function addFiles(fileList: FileList | null): void {
    if (!fileList) {
      return;
    }
    const incoming = Array.from(fileList);
    const existing = new Set(files.map((file) => `${file.name}:${file.size}`));
    onFilesChange([...files, ...incoming.filter((file) => !existing.has(`${file.name}:${file.size}`))]);
  }

  function handleInput(event: ChangeEvent<HTMLInputElement>): void {
    addFiles(event.target.files);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>): void {
    event.preventDefault();
    addFiles(event.dataTransfer.files);
  }

  return (
    <label
      className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-clinical-line bg-white px-6 py-8 text-center hover:bg-slate-50"
      onDragOver={(event) => event.preventDefault()}
      onDrop={handleDrop}
    >
      <UploadCloud className="h-8 w-8 text-clinical-blue" />
      <span className="mt-3 text-sm font-semibold text-clinical-ink">Select or drop NIfTI files</span>
      <span className="mt-1 text-xs text-clinical-muted">Multiple .nii and .nii.gz files for one patient folder</span>
      <input className="sr-only" type="file" multiple accept=".nii,.gz" onChange={handleInput} />
    </label>
  );
}
