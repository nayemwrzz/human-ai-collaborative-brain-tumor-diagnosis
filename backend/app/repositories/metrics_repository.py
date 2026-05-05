from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.metrics import DiagnosticMetric, ExperimentResult, SegmentationMetric, TimeEfficiencyMetric


class MetricsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add_segmentation_metric(self, metric: SegmentationMetric) -> SegmentationMetric:
        self.db.add(metric)
        self.db.flush()
        return metric

    def add_diagnostic_metric(self, metric: DiagnosticMetric) -> DiagnosticMetric:
        self.db.add(metric)
        self.db.flush()
        return metric

    def add_time_metric(self, metric: TimeEfficiencyMetric) -> TimeEfficiencyMetric:
        self.db.add(metric)
        self.db.flush()
        return metric

    def add_experiment_result(self, result: ExperimentResult) -> ExperimentResult:
        self.db.add(result)
        self.db.flush()
        return result

    def submitted_count(self, user_id: UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count()).select_from(DiagnosticMetric).where(DiagnosticMetric.user_id == user_id)
            )
            or 0
        )
