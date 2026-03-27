# Running the Eval Lakehouse — End-to-End Guide

This guide walks through bringing up the full pipeline and running an evaluation
against the bundled `example_dataset`.

---

## Prerequisites

- Docker + Docker Compose
- Python 3.11.15
- `pipenv` (`pip install pipenv`)
- An AWS account with:
  - An S3 bucket (e.g. `saumitras01dev01`)
  - An IAM role + user for Polaris (created by `setup_aws_iam.sh`)
  - An AWS profile (`<your-aws-profile>`) or explicit access keys

---

## Step 1 — AWS IAM setup (one-time)

```bash
bash setup_aws_iam.sh
```

Creates `polaris-iceberg-role` (S3 access) and `polaris-user` (AssumeRole). Copy the printed credentials into `ops/.env`:

```
POLARIS_ROLE_ARN=arn:aws:iam::...
POLARIS_AWS_ACCESS_KEY_ID=...
POLARIS_AWS_SECRET_ACCESS_KEY=...
```

---

## Step 2 — Configure `ops/.env`

Fill in the blanks:

```
AWS_REGION=
AWS_PROFILE=

S3_BUCKET=your-s3-bucket
S3_WAREHOUSE_PATH=evallakehouse/warehouse

POLARIS_ROLE_ARN=arn:aws:iam::...   # from setup_aws_iam.sh
POLARIS_AWS_ACCESS_KEY_ID=...       # from setup_aws_iam.sh
POLARIS_AWS_SECRET_ACCESS_KEY=...   # from setup_aws_iam.sh

# Inference provider: openai | gemini
INFERENCE_PROVIDER=openai
OPENAI_API_KEY=your-openai-api-key

# Judge provider: openai | gemini
JUDGE_PROVIDER=openai
DEEPEVAL_JUDGE_MODEL=gpt-5.4-nano

# Agent (default: OpenAIAgent; use EchoAgent for testing without API calls)
DEFAULT_AGENT_CLS=evallakehouse.agents.openai_agent.OpenAIAgent
AGENT_MODEL=gpt-5.4-nano

# Google / Gemini (required when INFERENCE_PROVIDER=gemini or JUDGE_PROVIDER=gemini)
# Use GeminiAgent for Gemini inference: DEFAULT_AGENT_CLS=evallakehouse.agents.gemini_agent.GeminiAgent
GOOGLE_API_KEY=your-google-api-key
ADK_MODEL=gemini-2.5-flash-lite

# ADK-powered failure cluster summaries
CLUSTER_SUMMARY_ENABLED=true
```

---

## Step 3 — Start infrastructure

```bash
cd ops && ./start.sh
```

This starts Polaris, Kafka (KRaft mode, no Zookeeper), Postgres, Airflow, Trino, and Superset,
then creates the two Kafka topics (`agent-traces`, `agent-metrics`).

Verify:
```bash
docker ps --format "table {{.Names}}\t{{.Status}}"
# Expected: polaris, kafka, postgres, airflow, trino, superset all Up
```

Verify Kafka topics:
```bash
docker exec kafka /opt/kafka/bin/kafka-topics.sh --list --bootstrap-server localhost:9092
```

---

## Step 4 — Install dependencies

```bash
cd ..   # back to project root
pipenv install
pipenv shell
```

---

## Step 5 — Bootstrap Polaris metastore (one-time, fresh Postgres volume only)

> **Polaris now uses PostgreSQL as its metastore.** Catalog state (principals, credentials,
> catalog config) persists across container restarts. This step only needs to be run once
> per fresh Postgres volume — i.e. after `docker compose down -v` or on a brand new machine.

```bash
cd ops && ./bootstrap_polaris.sh && cd ..
```

This runs the `apache/polaris-admin-tool` Docker image to:
1. Create the `polaris_schema` tables in the `polaris` Postgres database
2. Bootstrap the `default-realm` with the fixed root credentials from `ops/.env`
   (`POLARIS_ROOT_CLIENT_ID` / `POLARIS_ROOT_CLIENT_SECRET`)

Verify the schema was created:
```bash
docker exec postgres psql -U airflow -d polaris -c "\dt polaris_schema.*"
# Expected: 6 tables — entities, events, grant_records, policy_mapping_record,
#           principal_authentication_data, version
```

---

## Step 6 — Setup Polaris catalog + Iceberg schema (one-time)

> Unlike the old in-memory setup, this only needs to run **once ever** (not after every restart).
> On subsequent restarts, Polaris reads everything from Postgres automatically.

```bash
python setup_polaris.py && python -m evallakehouse.lakehouse.schema_init
```

`setup_polaris.py` will:
1. Create the S3 warehouse prefix
2. Create the `eval_catalog` catalog in Polaris
3. Create a principal + roles with full privileges
4. Write `POLARIS_CLIENT_ID` and `POLARIS_CLIENT_SECRET` back into `ops/.env`

`schema_init` will create all Iceberg tables under `polaris.analytics.*` backed by S3.

Restart Trino to pick up the new OAuth credentials:

```bash
cd ops && docker compose up -d --force-recreate trino && cd ..
```

---

## Step 7 — Register Airflow DAGs (one-time per container start)

Airflow 3 parses DAGs asynchronously — they won't be available immediately after startup. Force registration now so triggers work:

```bash
docker exec airflow airflow dags reserialize
```

Verify all three DAGs are listed:
```bash
docker exec airflow airflow dags list
```

Unpause DAGs
```
docker exec airflow airflow dags unpause dataset_ingestion
docker exec airflow airflow dags unpause evaluation_run
docker exec airflow airflow dags unpause failure_clustering

```
---

## Step 7 — Spark streaming jobs

Spark streaming is now included in Docker Compose as `spark-trace-ingestion` and `spark-metrics-ingestion` services. They start automatically with `./start.sh`.

On first run, Docker will build the image (~2 min) — it downloads the required JARs (Iceberg, Kafka, hadoop-aws) into the image at build time.

To check status:
```bash
docker compose logs -f spark-trace-ingestion spark-metrics-ingestion
```

To restart after a failure:
```bash
cd ops && docker compose restart spark-trace-ingestion spark-metrics-ingestion
```

**What you lose without this step:**
- `agent_steps` table stays empty (no per-step trace data in Iceberg)
- `metric_events` table stays empty (no live metric stream)
- Replay engine won't have trace data to replay from

---

## Step 8 — Start the API

```bash
uvicorn evallakehouse.api.main:app --reload
```

On startup the API will automatically create the `jobs` table in Postgres (if it doesn't exist) and initialise a connection pool. Docs available at http://localhost:8000/docs

---

## Step 9 — Run the experiment

Before running an experiment, the dataset must be ingested into Iceberg. Trigger the `dataset_ingestion` DAG first:

```bash
docker exec airflow airflow dags trigger dataset_ingestion \
  --conf '{"dataset_id": "example_dataset", "version": "v1"}'
```

Wait for it to complete (green in Airflow UI), then trigger `evaluation_run`.

**To trigger from Airflow UI:**
1. Go to http://localhost:8080 → click the `evaluation_run` DAG name to open the detail page
2. Click the ▶ **Trigger DAG** button (top right) — a dialog appears with a **Configuration JSON** text area
3. Paste the config JSON into the text area:

```json
{
  "dataset_id": "example_dataset",
  "dataset_version": "v1",
  "model_name": "gpt-5.4-nano",
  "model_version": "v1",
  "agent_version": "v1",
  "prompt_version": "v1",
  "retriever_version": "v1"
}
```

4. Click **Trigger** — monitor progress in the Grid view.

Alternatively via CLI:
```bash
docker exec airflow airflow dags trigger evaluation_run \
  --conf '{"dataset_id": "example_dataset", "dataset_version": "v1", "model_name": "gpt-5.4-nano", "model_version": "v1", "agent_version": "v1", "prompt_version": "v1", "retriever_version": "v1"}'
```

The agent is controlled by `DEFAULT_AGENT_CLS` in `ops/.env`. To test without any API calls, pass `"agent_cls_path": "evallakehouse.agents.echo_agent.EchoAgent"` in the conf.

Failure clustering runs **only if** `"run_clustering": true` is passed in the conf (disabled by default). To enable:

```bash
docker exec airflow airflow dags trigger evaluation_run \
  --conf '{"dataset_id": "example_dataset", "dataset_version": "v1", "model_name": "gpt-5.4-nano", "model_version": "v1", "agent_version": "v1", "prompt_version": "v1", "retriever_version": "v1", "run_clustering": true}'
```

**To run with EchoAgent (no API calls, generates failing cases for testing):**
```bash
docker exec airflow airflow dags trigger evaluation_run \
  --conf '{"dataset_id": "example_dataset", "dataset_version": "v1", "model_name": "echo", "model_version": "v1", "agent_version": "v1", "prompt_version": "v1", "retriever_version": "v1", "agent_cls_path": "evallakehouse.agents.echo_agent.EchoAgent"}'
```

**To run with MockFailureAgent (no API calls, generates genuine category-based failures for testing clustering):**
```bash
docker exec airflow airflow dags trigger evaluation_run \
  --conf '{"dataset_id": "example_dataset", "dataset_version": "v1", "model_name": "mock-failure", "model_version": "v1", "agent_version": "v1", "prompt_version": "v1", "retriever_version": "v1", "agent_cls_path": "evallakehouse.agents.mock_failure_agent.MockFailureAgent"}'
```

**To trigger manually via the API:**

```bash
curl -X POST http://localhost:8000/api/v1/experiments \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_id": "example_dataset",
    "dataset_version": "v1",
    "model_name": "gpt-5.4-nano",
    "model_version": "v1",
    "agent_version": "v1",
    "prompt_version": "v1",
    "retriever_version": "v1"
  }'
```

This runs cases through `OpenAIAgent` (or whichever agent is set in `DEFAULT_AGENT_CLS`) using Ray, emits traces to Kafka, and persists results to Iceberg.

---

## Step 10 — Check results

Get the `run_id` from the experiment response, then:

```bash
# Confirm model metadata for a run
docker exec trino trino --server http://localhost:8081 --execute \
  "SELECT run_id, model_name, model_version, agent_version, run_timestamp FROM iceberg.analytics.experiment_runs WHERE run_id = 'run_<id>'"
```

```bash
# Case-level pass/fail + scores (includes tokens_used, latency_ms)
curl http://localhost:8000/api/v1/runs/run_<id>/results

# Per-metric breakdown
curl http://localhost:8000/api/v1/runs/run_<id>/metrics

# Model leaderboard
curl http://localhost:8000/api/v1/leaderboard
```

Or query via Trino (use fully-qualified names; quote reserved words like `case_id`):

```sql
SELECT "case_id", tokens_used, latency_ms
FROM iceberg.analytics.case_results
ORDER BY "case_id";
```

---

## Step 11 — Run failure clustering (optional)

```bash
# Trigger clustering
curl -X POST http://localhost:8000/api/v1/failure-clusters

# Read results (includes summary field)
curl http://localhost:8000/api/v1/failure-clusters
```

Or trigger via Airflow CLI:
```bash
docker exec airflow airflow dags trigger failure_clustering
```

Or run the clustering directly (outside Airflow):
```bash
docker exec airflow python -c "from evallakehouse.failure_analysis.clustering import run_failure_clustering; run_failure_clustering()"
```

Or via the Airflow UI at http://localhost:8080 → `failure_clustering` → Trigger.

**ADK-powered summaries (default when `CLUSTER_SUMMARY_ENABLED=true`):** Cluster summaries use the provider set by `INFERENCE_PROVIDER`. Requires `OPENAI_API_KEY` for OpenAI or `GOOGLE_API_KEY` + `ADK_MODEL` for Gemini. The MCP server is spawned automatically as a subprocess — no extra Docker container needed.

**Note:** Re-triggering clustering appends new rows — clear old data first if you want clean results:
```bash
curl -X DELETE "http://localhost:8000/api/v1/admin/iceberg/clear?tables=failure_clusters,cluster_members"
```

---

## Resetting all data (delete all runs and clusters)

To wipe all evaluation data and start fresh:

```bash
docker exec trino trino --server localhost:8081 --catalog iceberg --schema analytics --execute "
DELETE FROM cluster_members;
DELETE FROM failure_clusters;
DELETE FROM metric_results;
DELETE FROM metric_events;
DELETE FROM case_results;
DELETE FROM agent_steps;
DELETE FROM tool_calls;
DELETE FROM experiment_runs;
"
```

This does **not** affect `datasets` or `dataset_cases` — ingested datasets are preserved.

---

## Step 11b — Query failure clusters via Trino

**List all clusters with summary:**
```bash
docker exec trino trino --server http://localhost:8081 --execute \
  "SELECT cluster_id, summary, num_cases, created_at FROM iceberg.analytics.failure_clusters ORDER BY created_at DESC"
```

**List cluster members (which cases belong to which cluster):**
```bash
docker exec trino trino --server http://localhost:8081 --execute \
  "SELECT cluster_id, case_id, run_id FROM iceberg.analytics.cluster_members ORDER BY cluster_id, case_id"
```

**Full picture — clusters + members + correctness scores joined:**
```bash
docker exec trino trino --server http://localhost:8081 --execute \
  "SELECT fc.cluster_id, fc.summary, cm.case_id, cm.run_id, cr.correctness
   FROM iceberg.analytics.failure_clusters fc
   JOIN iceberg.analytics.cluster_members cm ON fc.cluster_id = cm.cluster_id
   JOIN iceberg.analytics.case_results cr ON cm.case_id = cr.case_id AND cm.run_id = cr.run_id
   ORDER BY fc.cluster_id, cm.case_id"
```

**Inspect a specific case (conversation + expected behavior):**
```bash
docker exec trino trino --server http://localhost:8081 --execute \
  "SELECT case_id, conversation, expected_behavior FROM iceberg.analytics.dataset_cases WHERE case_id = 'case_001'"
```

---

## Step 12 — Import Superset dashboards (one-time)

```bash
python setup_superset.py
```

Imports all ZIPs from `ops/superset/dashboards/` into Superset. Dashboards available at http://localhost:8088 (admin/admin). Uses Trino at http://localhost:8081 as the query engine.

---

## Services at a glance

| Service | URL |
|---|---|
| Polaris catalog | http://localhost:8181 |
| Kafka | localhost:9092 |
| Postgres | localhost:5432 |
| Airflow | http://localhost:8080 (admin/admin) |
| Trino | http://localhost:8081 |
| Superset | http://localhost:8088 (admin/admin) |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |

---
