"""
Experiment manager: orchestrates a full evaluation run using Ray.
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone

import ray

from evallakehouse.runner.experiment_config import ExperimentConfig
from evallakehouse.runner.ray_worker import evaluate_case
from evallakehouse.config.settings import get_settings


class ExperimentManager:
    def __init__(self, agent_cls_path: str | None = None):
        self.settings = get_settings()
        self.agent_cls_path = agent_cls_path or self.settings.agent.cls_path

    def run(self, config: ExperimentConfig) -> str:
        """Launch a full evaluation run. Returns run_id."""
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        from evallakehouse.datasets.models import ConversationTurn
        import json

        run_id = f"run_{uuid.uuid4().hex[:12]}"

        spark = IcebergCatalog(self.settings).get_or_create()
        ic = self.settings.iceberg
        rows = (
            spark.table(ic.full_table("dataset_cases"))
            .filter(f"dataset_id = '{config.dataset_id}' AND dataset_version = '{config.dataset_version}'")
            .collect()
        )
        if not rows:
            raise ValueError(
                f"No cases found in Iceberg for dataset_id='{config.dataset_id}' "
                f"version='{config.dataset_version}'. Run dataset_ingestion first."
            )

        from evallakehouse.datasets.models import EvalCase
        cases = [
            EvalCase(
                case_id=r.case_id,
                dataset_id=r.dataset_id,
                dataset_version=r.dataset_version,
                conversation=[ConversationTurn.from_dict(t) for t in json.loads(r.conversation)],
                expected_behavior=json.loads(r.expected_behavior),
                metadata=dict(r.metadata) if r.metadata else {},
            )
            for r in rows
        ]

        if not ray.is_initialized():
            ray.init(ignore_reinit_error=True, _system_config={"local_fs_capacity_threshold": 0.999})

        futures = [
            evaluate_case.remote(
                c.to_dict(), run_id, self.agent_cls_path, []
            )
            for c in cases
        ]

        results = ray.get(futures)
        self._persist_results(run_id, config, results)
        return run_id

    def _persist_results(self, run_id: str, config: ExperimentConfig, results: list[dict]):
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        from pyspark.sql import Row

        spark = IcebergCatalog(self.settings).get_or_create()
        ic = self.settings.iceberg
        now = datetime.now(timezone.utc)

        # Write experiment_runs
        run_row = Row(
            run_id=run_id,
            dataset_id=config.dataset_id,
            dataset_version=config.dataset_version,
            model_name=config.model_name,
            model_version=config.model_version,
            agent_version=config.agent_version,
            prompt_version=config.prompt_version,
            retriever_version=config.retriever_version,
            metric_suite_version=config.metric_suite_version,
            git_commit=config.git_commit,
            config=json.dumps(config.extra),
            run_timestamp=now,
        )
        spark.createDataFrame([run_row]).writeTo(ic.full_table("experiment_runs")).append()

        # Write case_results
        case_rows = [
            Row(
                run_id=r["run_id"],
                case_id=r["case_id"],
                correctness=r["correctness"],
                faithfulness=r["faithfulness"],
                latency_ms=r["latency_ms"],
                tokens_used=r["tokens_used"],
                pass_fail=r["pass_fail"],
            )
            for r in results
        ]
        spark.createDataFrame(case_rows).writeTo(ic.full_table("case_results")).append()

        # Write metric_results
        metric_rows = [
            Row(
                run_id=r["run_id"],
                case_id=r["case_id"],
                step_id=0,
                metric_name=m["metric_name"],
                metric_value=m["metric_value"],
            )
            for r in results
            for m in r.get("metric_results", [])
        ]
        if metric_rows:
            spark.createDataFrame(metric_rows).writeTo(ic.full_table("metric_results")).append()

        print(f"Run {run_id}: {len(results)} cases persisted.")
