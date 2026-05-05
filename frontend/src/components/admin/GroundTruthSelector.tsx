import type { DetectedNiftiFileType } from "../../utils/detectNiftiFileType";

interface GroundTruthSelectorProps {
  detections: DetectedNiftiFileType[];
  value: string | null;
  onChange: (value: string | null) => void;
}

export function GroundTruthSelector({ detections, value, onChange }: GroundTruthSelectorProps) {
  const candidates = detections.filter((item) => item.isGroundTruthCandidate);

  if (candidates.length === 0) {
    return <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">No ground-truth segmentation candidate detected.</p>;
  }

  return (
    <fieldset className="rounded-lg border border-clinical-line p-4">
      <legend className="px-1 text-sm font-semibold text-clinical-ink">Active ground truth segmentation</legend>
      <div className="mt-3 space-y-2">
        {candidates.map((candidate) => (
          <label key={candidate.filename} className="flex items-center gap-2 text-sm text-clinical-ink">
            <input
              type="radio"
              name="active-ground-truth"
              checked={value === candidate.filename}
              onChange={() => onChange(candidate.filename)}
            />
            {candidate.filename}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
