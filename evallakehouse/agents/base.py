from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder


class BaseAgent(ABC):
    """
    All agent implementations must subclass BaseAgent.
    The recorder is injected so every agent automatically emits structured traces.
    """

    @abstractmethod
    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        """
        Execute the agent for a single eval case.
        Use recorder.record(...) to emit trace events.
        Return the final assistant response string.
        """

    @property
    def version(self) -> str:
        return "v1"
