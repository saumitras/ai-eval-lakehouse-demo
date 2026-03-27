from __future__ import annotations
import uuid
from evallakehouse.config.settings import get_settings
from evallakehouse.datasets.models import EvalCase, ConversationTurn
from evallakehouse.trace_capture.models import TraceEvent


class ReplayEngine:
    def __init__(self):
        self.settings = get_settings()

    def load_trace(self, run_id: str, case_id: str) -> list[TraceEvent]:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        spark = IcebergCatalog(self.settings).get_or_create()
        ic = self.settings.iceberg
        rows = (
            spark.table(ic.full_table("agent_steps"))
            .filter(f"run_id = '{run_id}' AND case_id = '{case_id}'")
            .orderBy("step_id")
            .collect()
        )
        return [
            TraceEvent(
                run_id=r.run_id, case_id=r.case_id, step_id=r.step_id,
                step_type=r.step_type, role=r.role or "", content=r.content or "",
                tool_name=r.tool_name or "", latency_ms=r.latency_ms or 0,
                tokens_prompt=r.tokens_prompt or 0, tokens_completion=r.tokens_completion or 0,
                context=r.context or "",
            )
            for r in rows
        ]

    def replay(self, original_run_id: str, case_id: str, agent_cls_path: str, new_model: str = "") -> str:
        import importlib
        trace = self.load_trace(original_run_id, case_id)

        conversation = [
            ConversationTurn(
                role=e.role,
                content=e.content,
                context=e.parsed_context(),
            )
            for e in trace if e.step_type == "user"
        ]
        case = EvalCase(
            case_id=case_id,
            dataset_id="replay",
            dataset_version="replay",
            conversation=conversation,
            metadata={"original_run_id": original_run_id, "frozen": "true"},
        )

        module_path, cls_name = agent_cls_path.rsplit(".", 1)
        agent = getattr(importlib.import_module(module_path), cls_name)()

        from evallakehouse.trace_capture.emitter import TraceEmitter
        from evallakehouse.trace_capture.recorder import TraceRecorder

        new_run_id = f"replay_{uuid.uuid4().hex[:12]}"
        with TraceEmitter(self.settings.kafka) as emitter:
            recorder = TraceRecorder(new_run_id, case_id, emitter)
            agent.run(case, recorder)

        return new_run_id
