"""
Airflow DAG: run a full evaluation experiment then cluster failures.
Triggered with conf matching ExperimentRequest fields + optional agent_cls_path.
"""
from __future__ import annotations
from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import time

API_BASE = "http://localhost:8000/api/v1"
POLL_INTERVAL = 30
POLL_REQUEST_TIMEOUT = 10
REQUEST_TIMEOUT = 30
EVAL_TASK_TIMEOUT_MINUTES = 30
CLUSTER_TASK_TIMEOUT_MINUTES = 10

def _poll(job_id: str, poll_interval: int = POLL_INTERVAL):
    import requests
    while True:
        time.sleep(poll_interval)
        status = requests.get(f"{API_BASE}/jobs/{job_id}", timeout=POLL_REQUEST_TIMEOUT).json()
        if status["status"] == "completed":
            return status.get("result") or {}
        if status["status"] == "failed":
            raise RuntimeError(f"Job {job_id} failed: {status['error']}")


def _run_experiment(**context):
    import requests
    conf = context["dag_run"].conf or {}
    if "dataset_id" not in conf:
        raise ValueError("conf must include at least 'dataset_id' and 'dataset_version'")
    resp = requests.post(f"{API_BASE}/experiments", json=conf, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    job_id = resp.json()["job_id"]
    result = _poll(job_id)
    context["ti"].xcom_push(key="run_id", value=result.get("run_id"))


def _cluster_failures(**context):
    import requests
    conf = context["dag_run"].conf or {}
    if not conf.get("run_clustering", False):
        print("Skipping failure clustering (set run_clustering=true in conf to enable).")
        return
    resp = requests.post(f"{API_BASE}/failure-clusters", timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    job_id = resp.json()["job_id"]
    _poll(job_id)


with DAG(
    dag_id="evaluation_run",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["eval-lakehouse"],
) as dag:
    run = PythonOperator(task_id="run_evaluation", python_callable=_run_experiment,
                          execution_timeout=timedelta(minutes=EVAL_TASK_TIMEOUT_MINUTES))
    cluster = PythonOperator(task_id="cluster_failures", python_callable=_cluster_failures,
                             execution_timeout=timedelta(minutes=CLUSTER_TASK_TIMEOUT_MINUTES))
    run >> cluster
