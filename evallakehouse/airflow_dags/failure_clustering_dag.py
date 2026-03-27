"""
Airflow DAG: standalone failure clustering job (scheduled nightly).
"""
from __future__ import annotations
from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import time

API_BASE = "http://localhost:8000/api/v1"
POLL_INTERVAL = 30
POLL_MAX_ATTEMPTS = 20
REQUEST_TIMEOUT = 30
POLL_REQUEST_TIMEOUT = 10
DEFAULT_MIN_CLUSTER_SIZE = 2
TASK_TIMEOUT_MINUTES = 10


def _cluster(**context):
    import requests
    conf = context["dag_run"].conf or {}
    min_cluster_size = int(conf.get("min_cluster_size", DEFAULT_MIN_CLUSTER_SIZE))
    resp = requests.post(
        f"{API_BASE}/failure-clusters",
        params={"min_cluster_size": min_cluster_size},
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    job_id = resp.json()["job_id"]

    for _ in range(POLL_MAX_ATTEMPTS):
        time.sleep(POLL_INTERVAL)
        status = requests.get(f"{API_BASE}/jobs/{job_id}", timeout=POLL_REQUEST_TIMEOUT).json()
        if status["status"] == "completed":
            return
        if status["status"] == "failed":
            raise RuntimeError(f"Clustering failed: {status['error']}")
    raise RuntimeError("Clustering timed out")


with DAG(
    dag_id="failure_clustering",
    start_date=datetime(2026, 1, 1),
    schedule="0 2 * * *",
    catchup=False,
    tags=["eval-lakehouse"],
) as dag:
    PythonOperator(task_id="cluster_failures", python_callable=_cluster,
                   execution_timeout=timedelta(minutes=TASK_TIMEOUT_MINUTES))
