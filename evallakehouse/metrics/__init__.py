import os
from evallakehouse.metrics.base import BaseMetric, MetricResult
from evallakehouse.metrics.deepeval_metrics import (
    CorrectnessMetric,
    FaithfulnessMetric,
    ContextRecallMetric,
    ContextPrecisionMetric,
    DEFAULT_METRICS,
)


def configure_judge(judge_model: str):
    os.environ["DEEPEVAL_JUDGE_MODEL"] = judge_model


def run_metrics(
    response: str,
    case_context: dict,
    metrics: list[BaseMetric] | None = None,
) -> list[MetricResult]:
    suite = metrics or DEFAULT_METRICS
    return [m.compute(response, case_context) for m in suite]
