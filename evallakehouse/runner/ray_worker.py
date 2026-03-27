"""
Ray remote task: evaluate a single case.
Kept as a module-level function so Ray can serialise it cleanly.
"""
from __future__ import annotations
import ray
from evallakehouse.datasets.models import EvalCase
from evallakehouse.agents.base import BaseAgent
from evallakehouse.metrics.base import BaseMetric, MetricResult
from evallakehouse.trace_capture.emitter import TraceEmitter
from evallakehouse.trace_capture.recorder import TraceRecorder
from evallakehouse.config.settings import get_settings


@ray.remote
def evaluate_case(
    case_dict: dict,
    run_id: str,
    agent_cls_path: str,
    metric_names: list[str],
) -> dict:
    """
    Deserialise the case, run the agent, compute metrics, emit traces.
    Returns a dict suitable for writing to case_results.
    """
    import importlib
    import time
    import json

    settings = get_settings()
    case = EvalCase(**{
        k: json.loads(v) if k in ("conversation", "expected_behavior") else v
        for k, v in case_dict.items()
    })
    # Re-hydrate conversation turns
    from evallakehouse.datasets.models import ConversationTurn
    case.conversation = [ConversationTurn.from_dict(t) for t in case.conversation]

    # Dynamically load agent class
    module_path, cls_name = agent_cls_path.rsplit(".", 1)
    module = importlib.import_module(module_path)
    agent: BaseAgent = getattr(module, cls_name)()

    with TraceEmitter(settings.kafka) as emitter:
        recorder = TraceRecorder(run_id, case.case_id, emitter)

        t0 = time.time()
        response = agent.run(case, recorder)
        latency_ms = int((time.time() - t0) * 1000)

        # Build context for metrics — retrieval_context comes from sources
        # recorded by the agent during the run, falling back to sources
        # embedded in the dataset case itself.
        user_turns = [t for t in case.conversation if t.role == "user"]
        retrieval_context = recorder.retrieval_context() or case.retrieval_context()
        case_context = {
            "input": user_turns[-1].content if user_turns else "",
            "expected_output": ", ".join(case.expected_behavior.get("contains", [])) if isinstance(case.expected_behavior, dict) else str(case.expected_behavior),
            "retrieval_context": retrieval_context,
        }

        # Compute metrics
        from evallakehouse.metrics import run_metrics, configure_judge
        configure_judge(settings.deepeval.judge_model)
        results: list[MetricResult] = run_metrics(response, case_context)

        for r in results:
            recorder.record_metric(r.metric_name, r.metric_value)

        correctness = next((r.metric_value for r in results if r.metric_name == "correctness"), 0.0)
        faithfulness = next((r.metric_value for r in results if r.metric_name == "faithfulness"), 0.0)

        return {
            "run_id": run_id,
            "case_id": case.case_id,
            "correctness": correctness,
            "faithfulness": faithfulness,
            "latency_ms": latency_ms,
            "tokens_used": recorder.tokens_used(),
            "pass_fail": correctness >= 0.7,
            "metric_results": [
                {"metric_name": r.metric_name, "metric_value": r.metric_value}
                for r in results
            ],
        }
