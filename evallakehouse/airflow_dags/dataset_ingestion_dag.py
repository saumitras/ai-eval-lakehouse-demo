"""
Airflow DAG: ingest a dataset JSONL into Iceberg dataset_cases.
Triggered with conf: {"dataset_id": "...", "version": "v1", "datasets_root": "datasets"}
"""
from __future__ import annotations
from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import time

API_BASE = "http://localhost:8000/api/v1"
POLL_INTERVAL = 30
POLL_MAX_ATTEMPTS = 30
REQUEST_TIMEOUT = 30
POLL_REQUEST_TIMEOUT = 10
TASK_TIMEOUT_MINUTES = 15


def _ingest(**context):
    import requests
    conf = context["dag_run"].conf or {}
    if "dataset_id" not in conf:
        raise ValueError("conf must include 'dataset_id' and 'version'")
    resp = requests.post(f"{API_BASE}/datasets/ingest", json={
        "dataset_id": conf["dataset_id"],
        "version": conf["version"],
        "datasets_root": conf.get("datasets_root", "datasets"),
    }, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    job_id = resp.json()["job_id"]

    for _ in range(POLL_MAX_ATTEMPTS):
        time.sleep(POLL_INTERVAL)
        status = requests.get(f"{API_BASE}/jobs/{job_id}", timeout=POLL_REQUEST_TIMEOUT).json()
        if status["status"] == "completed":
            return
        if status["status"] == "failed":
            raise RuntimeError(f"Ingest job failed: {status['error']}")
    raise RuntimeError("Ingest timed out")


with DAG(
    dag_id="dataset_ingestion",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["eval-lakehouse"],
) as dag:
    PythonOperator(task_id="ingest_dataset", python_callable=_ingest,
                   execution_timeout=timedelta(minutes=TASK_TIMEOUT_MINUTES))
