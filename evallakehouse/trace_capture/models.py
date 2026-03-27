from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Literal
import json

StepType = Literal["user", "assistant", "tool_call", "tool_result", "retrieval", "system", "metric"]


@dataclass
class TraceEvent:
    run_id: str
    case_id: str
    step_id: int
    step_type: StepType
    role: str = ""
    content: str = ""
    tool_name: str = ""
    latency_ms: int = 0
    tokens_prompt: int = 0
    tokens_completion: int = 0
    context: str = ""          # JSON-serialised list[str] of retrieved context used in this step
    extra: dict[str, Any] = field(default_factory=dict)
    event_time: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra", None)
        return d

    def parsed_context(self) -> list[str]:
        return json.loads(self.context) if self.context else []
