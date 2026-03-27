"""DeepEval-backed metrics."""
from __future__ import annotations
import os
from evallakehouse.metrics.base import BaseMetric, MetricResult


def _judge_model():
    provider = os.environ.get("JUDGE_PROVIDER", "openai").lower()
    model = os.environ.get("DEEPEVAL_JUDGE_MODEL", "gpt-4o")
    if provider == "gemini":
        from deepeval.models import GeminiModel
        return GeminiModel(model=model, api_key=os.environ.get("GOOGLE_API_KEY"))
    from deepeval.models import GPTModel
    return GPTModel(model=model, api_key=os.environ.get("OPENAI_API_KEY"))


class CorrectnessMetric(BaseMetric):
    """LLM-as-judge correctness using DeepEval GEval."""

    @property
    def name(self) -> str:
        return "correctness"

    def compute(self, response: str, case_context: dict) -> MetricResult:
        try:
            from deepeval.metrics import GEval
            from deepeval.test_case import LLMTestCase, LLMTestCaseParams
            from deepeval import evaluate

            metric = GEval(
                name="Correctness",
                criteria="Does the actual output correctly answer the input question? The expected output indicates the correct answer — use it as ground truth.",
                evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.EXPECTED_OUTPUT],
                model=_judge_model(),
            )
            test_case = LLMTestCase(
                input=case_context.get("input", ""),
                actual_output=response,
                expected_output=case_context.get("expected_output", ""),
            )
            metric.measure(test_case)
            return MetricResult(self.name, metric.score, metric.reason or "")
        except Exception as e:
            return MetricResult(self.name, 0.0, str(e))


class FaithfulnessMetric(BaseMetric):
    @property
    def name(self) -> str:
        return "faithfulness"

    def compute(self, response: str, case_context: dict) -> MetricResult:
        try:
            from deepeval.metrics import FaithfulnessMetric as DFaithfulness
            from deepeval.test_case import LLMTestCase

            metric = DFaithfulness(model=_judge_model())
            test_case = LLMTestCase(
                input=case_context.get("input", ""),
                actual_output=response,
                retrieval_context=case_context.get("retrieval_context", []),
            )
            metric.measure(test_case)
            return MetricResult(self.name, metric.score, metric.reason or "")
        except Exception as e:
            return MetricResult(self.name, 0.0, str(e))


class ContextRecallMetric(BaseMetric):
    @property
    def name(self) -> str:
        return "context_recall"

    def compute(self, response: str, case_context: dict) -> MetricResult:
        try:
            from deepeval.metrics import ContextualRecallMetric
            from deepeval.test_case import LLMTestCase

            metric = ContextualRecallMetric(model=_judge_model())
            test_case = LLMTestCase(
                input=case_context.get("input", ""),
                actual_output=response,
                expected_output=case_context.get("expected_output", ""),
                retrieval_context=case_context.get("retrieval_context", []),
            )
            metric.measure(test_case)
            return MetricResult(self.name, metric.score, metric.reason or "")
        except Exception as e:
            return MetricResult(self.name, 0.0, str(e))


class ContextPrecisionMetric(BaseMetric):
    @property
    def name(self) -> str:
        return "context_precision"

    def compute(self, response: str, case_context: dict) -> MetricResult:
        try:
            from deepeval.metrics import ContextualPrecisionMetric
            from deepeval.test_case import LLMTestCase

            metric = ContextualPrecisionMetric(model=_judge_model())
            test_case = LLMTestCase(
                input=case_context.get("input", ""),
                actual_output=response,
                expected_output=case_context.get("expected_output", ""),
                retrieval_context=case_context.get("retrieval_context", []),
            )
            metric.measure(test_case)
            return MetricResult(self.name, metric.score, metric.reason or "")
        except Exception as e:
            return MetricResult(self.name, 0.0, str(e))


# Default metric suite
DEFAULT_METRICS: list[BaseMetric] = [
    CorrectnessMetric(),
    FaithfulnessMetric(),
    ContextRecallMetric(),
    ContextPrecisionMetric(),
]
