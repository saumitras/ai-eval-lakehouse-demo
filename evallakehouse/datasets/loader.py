from __future__ import annotations
import json
from pathlib import Path
from typing import Iterator
from evallakehouse.datasets.models import EvalCase, ConversationTurn


def load_jsonl(path: str | Path, dataset_id: str, dataset_version: str) -> Iterator[EvalCase]:
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            yield EvalCase(
                case_id=raw["case_id"],
                dataset_id=dataset_id,
                dataset_version=dataset_version,
                conversation=[ConversationTurn.from_dict(t) for t in raw.get("conversation", [])],
                expected_behavior=raw.get("expected_behavior", {}),
                metadata={k: str(v) for k, v in raw.get("metadata", {}).items()},
            )


def load_dataset(dataset_id: str, version: str, datasets_root: str = "datasets") -> list[EvalCase]:
    path = Path(datasets_root) / dataset_id / f"{version}.jsonl"
    return list(load_jsonl(path, dataset_id, version))
