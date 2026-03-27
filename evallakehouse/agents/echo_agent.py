from __future__ import annotations
from evallakehouse.agents.base import BaseAgent
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder


class EchoAgent(BaseAgent):
    """Returns the last user message as the assistant response."""

    @property
    def version(self) -> str:
        return "echo_v1"

    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        last_user = ""
        for turn in case.conversation:
            if turn.role == "user":
                recorder.record("user", role="user", content=turn.content)
                last_user = turn.content
            elif turn.role == "assistant":
                recorder.record("assistant", role="assistant", content=turn.content,
                                context=turn.context or None)

        response = f"[echo] {last_user}"
        recorder.record("assistant", role="assistant", content=response)
        return response
