from __future__ import annotations
from fastapi import APIRouter, HTTPException, BackgroundTasks
from evallakehouse.api.schemas import ExperimentRequest, DatasetIngestRequest, ReplayRequest
from evallakehouse.runner.experiment_config import ExperimentConfig
from evallakehouse.runner.experiment_manager import ExperimentManager
from evallakehouse.datasets.ingestion import ingest_dataset
from evallakehouse.replay_engine.replay import ReplayEngine
from evallakehouse.config.settings import get_settings
from evallakehouse.api.jobs import create_job, complete_job, fail_job, get_job

router = APIRouter()


def _run_experiment_job(job_id: str, manager: ExperimentManager, config: ExperimentConfig):
    try:
        run_id = manager.run(config)
        complete_job(job_id, {"run_id": run_id})
    except Exception as e:
        fail_job(job_id, str(e))


def _ingest_job(job_id: str, dataset_id: str, version: str, datasets_root: str):
    try:
        ingest_dataset(dataset_id, version, datasets_root)
        complete_job(job_id, {"dataset_id": dataset_id, "version": version})
    except Exception as e:
        fail_job(job_id, str(e))


def _cluster_job(job_id: str, min_cluster_size: int):
    try:
        from evallakehouse.failure_analysis.clustering import run_failure_clustering
        run_failure_clustering(min_cluster_size=min_cluster_size)
        complete_job(job_id, {})
    except Exception as e:
        fail_job(job_id, str(e))


@router.get("/jobs/{job_id}", summary="Poll async job status")
def job_status(job_id: str):
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job_id": job_id, **job}


@router.post("/experiments", summary="Launch an evaluation experiment")
def launch_experiment(req: ExperimentRequest, background_tasks: BackgroundTasks):
    config = ExperimentConfig(
        dataset_id=req.dataset_id,
        dataset_version=req.dataset_version,
        model_name=req.model_name,
        model_version=req.model_version,
        agent_version=req.agent_version,
        prompt_version=req.prompt_version,
        retriever_version=req.retriever_version,
        metric_suite_version=req.metric_suite_version,
        git_commit=req.git_commit,
        extra=req.extra,
    )
    manager = ExperimentManager(agent_cls_path=req.agent_cls_path)
    job_id = create_job()
    background_tasks.add_task(_run_experiment_job, job_id, manager, config)
    return {"status": "started", "job_id": job_id}


@router.post("/datasets/ingest", summary="Ingest a dataset JSONL into Iceberg")
def ingest(req: DatasetIngestRequest, background_tasks: BackgroundTasks):
    job_id = create_job()
    background_tasks.add_task(_ingest_job, job_id, req.dataset_id, req.version, req.datasets_root)
    return {"status": "started", "job_id": job_id}


@router.post("/replay", summary="Replay a stored trace with a new agent/model")
def replay(req: ReplayRequest, background_tasks: BackgroundTasks):
    engine = ReplayEngine()
    background_tasks.add_task(
        engine.replay,
        req.original_run_id,
        req.case_id,
        req.agent_cls_path,
        req.new_model,
    )
    return {"status": "started", "original_run_id": req.original_run_id}


@router.get("/runs/{run_id}/results", summary="Get case results for a run")
def get_run_results(run_id: str):
    try:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        settings = get_settings()
        spark = IcebergCatalog(settings).get_or_create()
        ic = settings.iceberg
        rows = (
            spark.table(ic.full_table("case_results"))
            .filter(f"run_id = '{run_id}'")
            .collect()
        )
        return [r.asDict() for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/runs/{run_id}/metrics", summary="Get metric results for a run")
def get_run_metrics(run_id: str):
    try:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        settings = get_settings()
        spark = IcebergCatalog(settings).get_or_create()
        ic = settings.iceberg
        rows = (
            spark.table(ic.full_table("metric_results"))
            .filter(f"run_id = '{run_id}'")
            .collect()
        )
        return [r.asDict() for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/leaderboard", summary="Model accuracy leaderboard")
def leaderboard():
    try:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        settings = get_settings()
        spark = IcebergCatalog(settings).get_or_create()
        ic = settings.iceberg
        rows = spark.sql(f"""
            SELECT r.model_name, AVG(c.correctness) AS avg_correctness, COUNT(*) AS total_cases
            FROM {ic.full_table('experiment_runs')} r
            JOIN {ic.full_table('case_results')} c ON r.run_id = c.run_id
            GROUP BY r.model_name
            ORDER BY avg_correctness DESC
        """).collect()
        return [r.asDict() for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/failure-clusters", summary="Trigger failure clustering")
def trigger_failure_clusters(background_tasks: BackgroundTasks, min_cluster_size: int = 2):
    job_id = create_job()
    background_tasks.add_task(_cluster_job, job_id, min_cluster_size)
    return {"status": "started", "job_id": job_id}


@router.delete("/admin/iceberg/clear", summary="Truncate Iceberg tables (destructive)")
def clear_iceberg(tables: str = "all"):
    """
    Truncate Iceberg tables. Use ?tables=all or a comma-separated list:
    dataset_cases, experiment_runs, case_results, metric_results,
    metric_events, agent_steps, tool_calls, failure_clusters, cluster_members
    """
    try:
        settings = get_settings()
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        spark = IcebergCatalog(settings).get_or_create()
        ic = settings.iceberg

        all_tables = [
            "dataset_cases", "experiment_runs", "case_results", "metric_results",
            "metric_events", "agent_steps", "tool_calls", "failure_clusters", "cluster_members",
        ]
        targets = all_tables if tables == "all" else [t.strip() for t in tables.split(",")]
        invalid = [t for t in targets if t not in all_tables]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Unknown tables: {invalid}")

        cleared = []
        for table in targets:
            spark.sql(f"DELETE FROM {ic.full_table(table)} WHERE true")
            cleared.append(table)

        return {"cleared": cleared}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/failure-clusters", summary="List failure clusters")
def failure_clusters():
    try:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        settings = get_settings()
        spark = IcebergCatalog(settings).get_or_create()
        ic = settings.iceberg
        rows = (
            spark.table(ic.full_table("failure_clusters"))
            .select("cluster_id", "summary", "num_cases", "created_at")
            .orderBy("num_cases", ascending=False)
            .collect()
        )
        return [r.asDict() for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
