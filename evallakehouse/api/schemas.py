from __future__ import annotations
from pydantic import BaseModel
from typing import Any


from evallakehouse.config.settings import get_settings as _get_settings

_default_agent = _get_settings().agent.cls_path


class ExperimentRequest(BaseModel):
    dataset_id: str
    dataset_version: str
    model_name: str
    model_version: str = "v1"
    agent_version: str = "v1"
    prompt_version: str = "v1"
    retriever_version: str = "v1"
    metric_suite_version: str = "v1"
    git_commit: str = ""
    agent_cls_path: str = _default_agent
    extra: dict[str, Any] = {}


class DatasetIngestRequest(BaseModel):
    dataset_id: str
    version: str
    datasets_root: str = "datasets"


class ReplayRequest(BaseModel):
    original_run_id: str
    case_id: str
    agent_cls_path: str = _default_agent
    new_model: str = ""
