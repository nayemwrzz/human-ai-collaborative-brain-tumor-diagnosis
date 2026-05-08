import type { AiResult } from "../../types/ai";
import type { MetricResult } from "../../types/metrics";

interface AIAssistedComparisonProps {
  aiResult: AiResult;
  reviewedMetrics?: MetricResult | null;
}

export function AIAssistedComparison({ aiResult, reviewedMetrics }: AIAssistedComparisonProps) {
  const aiMetrics = aiResult.aiMetrics;
  return (
    <section className="mt-6 border-t border-clinical-line pt-4 text-sm">
      <p className="font-semibold text-clinical-ink">AI-only vs reviewed</p>
      <div className="mt-3 grid grid-cols-4 gap-2 text-xs">
        <span className="font-semibold text-clinical-muted">Metric</span>
        <span className="font-semibold text-clinical-muted">AI-only</span>
        <span className="font-semibold text-clinical-muted">Reviewed</span>
        <span className="font-semibold text-clinical-muted">Δ</span>
        <ComparisonRow label="Dice" ai={aiMetrics?.diceScore} reviewed={reviewedMetrics?.diceScore} />
        <ComparisonRow label="IoU" ai={aiMetrics?.iouScore} reviewed={reviewedMetrics?.iouScore} />
        <ComparisonRow label="Precision" ai={aiMetrics?.precisionScore} reviewed={reviewedMetrics?.precisionScore} />
        <ComparisonRow label="Recall" ai={aiMetrics?.recallScore} reviewed={reviewedMetrics?.recallScore} />
      </div>
    </section>
  );
}

function ComparisonRow({ label, ai, reviewed }: { label: string; ai?: number | null; reviewed?: number | null }) {
  const delta = ai == null || reviewed == null ? null : reviewed - ai;
  return (
    <>
      <span>{label}</span>
      <span>{formatMetric(ai)}</span>
      <span>{formatMetric(reviewed)}</span>
      <span>{delta == null ? "-" : `${delta >= 0 ? "+" : ""}${delta.toFixed(3)}`}</span>
    </>
  );
}

function formatMetric(value?: number | null): string {
  return value == null ? "-" : value.toFixed(3);
}
