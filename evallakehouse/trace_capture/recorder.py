from __future__ import annotations
import json
from evallakehouse.trace_capture.models import TraceEvent
from evallakehouse.trace_capture.emitter import TraceEmitter


class TraceRecorder:
    def __init__(self, run_id: str, case_id: str, emitter: TraceEmitter):
        self.run_id = run_id
        self.case_id = case_id
        self._emitter = emitter
        self._step = 0
        self.events: list[TraceEvent] = []

    def _next_step(self) -> int:
        self._step += 1
        return self._step

    def record(self, step_type: str, context: list[str] | None = None, **kwargs) -> TraceEvent:
        event = TraceEvent(
            run_id=self.run_id,
            case_id=self.case_id,
            step_id=self._next_step(),
            step_type=step_type,
            context=json.dumps(context) if context else "",
            **kwargs,
        )
        self.events.append(event)
        self._emitter.emit_trace(event)
        return event

    def record_metric(self, metric_name: str, metric_value: float, step_id: int | None = None):
        self._emitter.emit_metric(
            self.run_id, self.case_id,
            step_id or self._step,
            metric_name, metric_value,
        )

    def tokens_used(self) -> int:
        return sum(e.tokens_prompt + e.tokens_completion for e in self.events)

    def retrieval_context(self) -> list[str]:
        """All context strings emitted across all recorded events."""
        seen, result = set(), []
        for event in self.events:
            for text in event.parsed_context():
                if text not in seen:
                    seen.add(text)
                    result.append(text)
        return result
