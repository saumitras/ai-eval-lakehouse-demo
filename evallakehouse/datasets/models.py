from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
import json


@dataclass
class ConversationTurn:
    role: str
    content: str
    context: list[str] = field(default_factory=list)  # retrieved context strings used to produce this turn

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.context:
            d["context"] = self.context
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ConversationTurn":
        return cls(
            role=d.get("role", ""),
            content=d.get("content", ""),
            context=d.get("context", []),
        )


@dataclass
class EvalCase:
    case_id: str
    dataset_id: str
    dataset_version: str
    conversation: list[ConversationTurn]
    expected_behavior: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, str] = field(default_factory=dict)

    def retrieval_context(self) -> list[str]:
        """All context strings across all turns — used as DeepEval retrieval_context."""
        return [c for turn in self.conversation for c in turn.context]

    def to_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "metadata": self.metadata,
            "conversation": json.dumps([t.to_dict() for t in self.conversation]),
            "expected_behavior": json.dumps(self.expected_behavior),
        }
