import type { TumorTypeOption, WhoGradeOption } from "../../types/lookup";

interface DiagnosticFormProps {
  tumorTypes: TumorTypeOption[];
  whoGrades: WhoGradeOption[];
  selectedTumorTypeId: number | null;
  selectedWhoGradeId: number | null;
  validationErrors: string[];
  disabled?: boolean;
  onTumorTypeChange: (value: number) => void;
  onWhoGradeChange: (value: number) => void;
}

export function DiagnosticForm({
  tumorTypes,
  whoGrades,
  selectedTumorTypeId,
  selectedWhoGradeId,
  validationErrors,
  onTumorTypeChange,
  onWhoGradeChange,
  disabled = false,
}: DiagnosticFormProps) {
  return (
    <div className="space-y-6">
      <section>
        <h3 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">Tumor classification</h3>
        <div className="mt-3 space-y-2">
          {tumorTypes.map((tumorType) => (
            <label key={tumorType.id} className="flex items-center gap-2 text-sm text-clinical-ink">
              <input
                type="radio"
                name="tumorClass"
                className="accent-clinical-blue"
                checked={selectedTumorTypeId === tumorType.id}
                disabled={disabled}
                onChange={() => onTumorTypeChange(tumorType.id)}
              />
              {tumorType.name}
            </label>
          ))}
        </div>
      </section>

      <section>
        <h3 className="text-sm font-semibold uppercase tracking-wide text-clinical-muted">WHO grade</h3>
        <div className="mt-3 space-y-2">
          {whoGrades.map((grade) => (
            <label key={grade.id} className="flex items-center gap-2 text-sm text-clinical-ink">
              <input
                type="radio"
                name="whoGrade"
                className="accent-clinical-teal"
                checked={selectedWhoGradeId === grade.id}
                disabled={disabled}
                onChange={() => onWhoGradeChange(grade.id)}
              />
              {grade.name}
            </label>
          ))}
        </div>
      </section>

      {validationErrors.length > 0 && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3">
          <p className="text-sm font-semibold text-red-700">Submit requirements</p>
          <ul className="mt-2 space-y-1 text-sm text-red-700">
            {validationErrors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
