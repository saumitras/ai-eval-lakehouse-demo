from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExperimentConfig:
    dataset_id: str
    dataset_version: str
    model_name: str
    model_version: str
    agent_version: str
    prompt_version: str
    retriever_version: str
    metric_suite_version: str = "v1"
    git_commit: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
