import { Bot, RotateCcw } from "lucide-react";

import type { AiResult } from "../../types/ai";
import { formatDuration } from "../../utils/time";
import { Button } from "../ui/Button";

interface AIDiagnosisPanelProps {
  aiResult?: AiResult | null;
  running: boolean;
  disabled?: boolean;
  error?: string | null;
  onRun: () => void;
  onRerun: () => void;
}

export function AIDiagnosisPanel({ aiResult, running, disabled, error, onRun, onRerun }: AIDiagnosisPanelProps) {
  const hasCompleted = aiResult?.status === "COMPLETED";

  return (
    <section className="rounded-md border border-clinical-line bg-clinical-panel p-4 text-sm">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="flex items-center gap-2 font-semibold text-clinical-ink">
            <Bot className="h-4 w-4" />
            AI diagnosis
          </p>
          <p className="mt-1 text-xs text-clinical-muted">Uses the external model server through the backend.</p>
        </div>
        <span className="rounded-md border border-clinical-line bg-white px-2 py-1 text-xs font-semibold uppercase text-clinical-muted">
          {running ? "running" : aiResult?.status?.toLowerCase() ?? "not run"}
        </span>
      </div>

      {!hasCompleted && (
        <Button className="mt-4 w-full" onClick={onRun} disabled={disabled || running}>
          {running ? "Running AI diagnosis..." : "Run AI Diagnosis"}
        </Button>
      )}
      {hasCompleted && !disabled && (
        <Button className="mt-4 w-full" variant="secondary" onClick={onRerun} disabled={running}>
          <RotateCcw className="h-4 w-4" />
          Retry AI diagnosis
        </Button>
      )}
      {error && <p className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}
      {aiResult?.errorMessage && <p className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{aiResult.errorMessage}</p>}

      {hasCompleted && (
        <div className="mt-4 space-y-4">
          <div>
            <p className="font-medium text-clinical-ink">Predictions</p>
            <dl className="mt-2 space-y-2">
              <MetricRow label="Tumor class" value={formatPrediction(aiResult.classification?.predictedLabel, aiResult.classification?.confidence)} />
              <MetricRow label="WHO grade" value={formatPrediction(aiResult.grading?.predictedLabel, aiResult.grading?.confidence)} />
              <MetricRow label="AI time" value={aiResult.processingTimeSeconds ? formatDuration(aiResult.processingTimeSeconds) : "-"} />
            </dl>
          </div>
        </div>
      )}
    </section>
  );
}

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-clinical-muted">{label}</dt>
      <dd className="text-right font-medium text-clinical-ink">{value}</dd>
    </div>
  );
}

function formatPrediction(label?: string | null, confidence?: number | null): string {
  if (!label) {
    return "-";
  }
  return confidence == null ? label : `${label} (${confidence.toFixed(1)}%)`;
}
