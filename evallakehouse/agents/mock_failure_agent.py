from __future__ import annotations
from evallakehouse.agents.base import BaseAgent
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder

# Hardcoded wrong answers per case — deliberately fail expected_behavior checks
_WRONG_ANSWERS: dict[str, str] = {
    "case_001": "The capital of France is Lyon.",                          # expects 'Paris'
    "case_002": "TCP is faster because it skips the connection handshake.", # expects 'UDP'
    "case_003": "No, not all bloops are lazzles.",                         # expects 'Yes'/'yes'
}
_DEFAULT_WRONG = "I don't know the answer to that question."


class MockFailureAgent(BaseAgent):
    """
    Returns hardcoded wrong answers per case to generate genuine failures for
    testing the failure clustering pipeline.
    """

    @property
    def version(self) -> str:
        return "mock_failure_v1"

    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        for turn in case.conversation:
            if turn.role == "user":
                recorder.record("user", role="user", content=turn.content)

        response = _WRONG_ANSWERS.get(case.case_id, _DEFAULT_WRONG)
        recorder.record("assistant", role="assistant", content=response)
        return response
