import { FormEvent, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { uploadPatientCase } from "../../api/adminCasesApi";
import { getTumorTypes, getWhoGrades } from "../../api/lookupApi";
import { FileDetectionTable } from "../../components/admin/FileDetectionTable";
import { GroundTruthSelector } from "../../components/admin/GroundTruthSelector";
import { PatientFileUploader } from "../../components/admin/PatientFileUploader";
import { Button } from "../../components/ui/Button";
import { chooseDefaultGroundTruthFilename, detectNiftiFileType } from "../../utils/detectNiftiFileType";

export function AdminCaseUploadPage() {
  const navigate = useNavigate();
  const [datasetName, setDatasetName] = useState("UTSW-GLIOMA");
  const [patientId, setPatientId] = useState("BT00001");
  const [tumorTypeId, setTumorTypeId] = useState("");
  const [whoGradeId, setWhoGradeId] = useState("");
  const [notes, setNotes] = useState("");
  const [duplicateStrategy, setDuplicateStrategy] = useState<"ERROR" | "ADD_MISSING_ONLY">("ERROR");
  const [files, setFiles] = useState<File[]>([]);
  const [activeGroundTruth, setActiveGroundTruth] = useState<string | null>(null);

  const tumorTypesQuery = useQuery({ queryKey: ["tumorTypes"], queryFn: getTumorTypes });
  const gradesQuery = useQuery({ queryKey: ["whoGrades"], queryFn: getWhoGrades });
  const detections = useMemo(() => files.map(detectNiftiFileType), [files]);
  const invalidFiles = detections.filter((item) => item.validationStatus === "Invalid");
  const visibleTumorTypes = useMemo(
    () => (tumorTypesQuery.data ?? []).filter((item) => !isBroadTumorType(item.code, item.name)),
    [tumorTypesQuery.data],
  );

  useEffect(() => {
    setActiveGroundTruth(chooseDefaultGroundTruthFilename(files));
  }, [files]);

  const uploadMutation = useMutation({
    mutationFn: uploadPatientCase,
    onSuccess: (response) => navigate(`/admin/cases/${response.case.id}`, { replace: true }),
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!tumorTypeId || !whoGradeId || files.length === 0 || invalidFiles.length > 0) {
      return;
    }
    uploadMutation.mutate({
      datasetName,
      patientId,
      tumorTypeId: Number(tumorTypeId),
      whoGradeId: Number(whoGradeId),
      notes,
      activeGroundTruthFilename: activeGroundTruth,
      duplicateStrategy,
      files,
    });
  }

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6">
        <h2 className="text-2xl font-semibold text-clinical-ink">Upload patient case</h2>
      </div>
      <form className="space-y-6" onSubmit={handleSubmit}>
        <section className="grid gap-4 rounded-lg border border-clinical-line bg-white p-5 shadow-sm md:grid-cols-2">
          <label className="text-sm font-semibold text-clinical-ink">Dataset name
            <input className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={datasetName} onChange={(event) => setDatasetName(event.target.value)} required />
          </label>
          <label className="text-sm font-semibold text-clinical-ink">Patient ID / case code
            <input className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={patientId} onChange={(event) => setPatientId(event.target.value)} required />
          </label>
          <label className="text-sm font-semibold text-clinical-ink">Ground truth tumor type
            <select className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={tumorTypeId} onChange={(event) => setTumorTypeId(event.target.value)} required>
              <option value="">Select tumor type</option>
              {visibleTumorTypes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
          <label className="text-sm font-semibold text-clinical-ink">Ground truth WHO grade
            <select className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3" value={whoGradeId} onChange={(event) => setWhoGradeId(event.target.value)} required>
              <option value="">Select WHO grade</option>
              {gradesQuery.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
          <label className="md:col-span-2 text-sm font-semibold text-clinical-ink">Notes
            <textarea className="mt-2 min-h-24 w-full rounded-md border border-clinical-line px-3 py-2" value={notes} onChange={(event) => setNotes(event.target.value)} />
          </label>
        </section>

        <PatientFileUploader files={files} onFilesChange={setFiles} />
        <FileDetectionTable files={files} detections={detections} />
        <GroundTruthSelector detections={detections} value={activeGroundTruth} onChange={setActiveGroundTruth} />

        <section className="rounded-lg border border-clinical-line bg-white p-5">
          <label className="text-sm font-semibold text-clinical-ink">Duplicate case strategy
            <select className="mt-2 h-11 w-full max-w-sm rounded-md border border-clinical-line px-3" value={duplicateStrategy} onChange={(event) => setDuplicateStrategy(event.target.value as "ERROR" | "ADD_MISSING_ONLY")}>
              <option value="ERROR">Error if case exists</option>
              <option value="ADD_MISSING_ONLY">Add missing files only</option>
            </select>
          </label>
          {uploadMutation.isError && <p className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">Upload failed. Check duplicate strategy and file names.</p>}
          {invalidFiles.length > 0 && <p className="mt-3 text-sm text-red-700">Remove invalid files before submitting.</p>}
          <div className="mt-5 flex gap-2">
            <Button type="submit" disabled={uploadMutation.isPending || files.length === 0 || invalidFiles.length > 0}>{uploadMutation.isPending ? "Uploading..." : "Submit case"}</Button>
            <Link to="/admin/cases"><Button type="button" variant="secondary">Cancel</Button></Link>
          </div>
        </section>
      </form>
    </main>
  );
}

function isBroadTumorType(code?: string | null, name?: string | null): boolean {
  const blocked = new Set(["PITUITARY", "GLIOMA", "MENINGIOMA", "OTHER"]);
  const normalizedCode = (code ?? "").trim().toUpperCase();
  const normalizedName = (name ?? "").trim().toUpperCase();
  return blocked.has(normalizedCode) || blocked.has(normalizedName);
}
