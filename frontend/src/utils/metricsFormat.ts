export function formatMetric(value?: number | null): string {
  return value === null || value === undefined ? "-" : value.toFixed(3);
}

export function formatPercent(value?: number | null): string {
  return value === null || value === undefined ? "-" : `${Math.round(value * 100)}%`;
}

export function formatBooleanMetric(value?: boolean | null): string {
  if (value === null || value === undefined) {
    return "-";
  }
  return value ? "Correct" : "Incorrect";
}
