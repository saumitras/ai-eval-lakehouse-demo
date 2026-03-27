# Lakehouse based AI Evaluation Platform

Demo project to show how to build a platform for scalable LLM evaluation using a lakehouse architecture. Runs evaluations in parallel with Ray, streams every agent trace into Apache Iceberg via Kafka and Spark, automatically clusters failure patterns using embeddings and a Google ADK agent via MCP, and makes all results queryable and reproducible across models, agents, and dataset versions.

Blog: https://saumitra.me/2026/2026-03-07-ai-eval-lakehouse/

![Architecture](architecture.png)


## Stack

| Plane | Responsibility | Key Technologies |
|---|---|---|
| Control | Orchestration, API, job tracking | [Airflow](https://airflow.apache.org), [FastAPI](https://fastapi.tiangolo.com), [PostgreSQL](https://www.postgresql.org) |
| Evaluation | Distributed agent execution, scoring, deterministic replay | [Ray](https://github.com/ray-project/ray), pluggable agents, [DeepEval](https://docs.confident-ai.com) |
| Streaming | Real-time trace ingestion | [Kafka](https://kafka.apache.org), [Spark Structured Streaming](https://spark.apache.org/docs/latest/streaming/index.html) |
| Lakehouse | Durable storage + catalog | [S3](https://aws.amazon.com/s3), [Apache Iceberg](https://iceberg.apache.org), [Apache Polaris](https://polaris.apache.org) |
| Analytics | Querying, dashboards, failure clustering | [Trino](https://trino.io), [Apache Superset](https://superset.apache.org) |
| Agentic Analysis | Failure cluster summarisation via LLM agent + tool calls | [Google ADK](https://google.github.io/adk-docs), [MCP](https://modelcontextprotocol.io) |


## Quick Start

See [RUNBOOK.md](RUNBOOK.md) for the full guide. Summary:

### 1. AWS IAM setup (one-time)

```bash
bash setup_aws_iam.sh
```

Creates `polaris-iceberg-role` and `polaris-user`. Copy the printed output into `ops/.env`:

```
POLARIS_ROLE_ARN=arn:aws:iam::<account_id>:role/polaris-iceberg-role
POLARIS_AWS_ACCESS_KEY_ID=<access_key>
POLARIS_AWS_SECRET_ACCESS_KEY=<secret_key>
```

### 2. Configure ops/.env

```bash
AWS_REGION=us-east-1
AWS_PROFILE=<your-aws-profile>

S3_BUCKET=<your-s3-bucket>
S3_WAREHOUSE_PATH=evallakehouse/warehouse

POLARIS_ROLE_ARN=arn:aws:iam::<account_id>:role/polaris-iceberg-role
POLARIS_AWS_ACCESS_KEY_ID=<access_key>
POLARIS_AWS_SECRET_ACCESS_KEY=<secret_key>

INFERENCE_PROVIDER=openai           # or gemini
OPENAI_API_KEY=<your-openai-key>

JUDGE_PROVIDER=openai               # or gemini
DEEPEVAL_JUDGE_MODEL=gpt-4o

DEFAULT_AGENT_CLS=evallakehouse.agents.openai_agent.OpenAIAgent
AGENT_MODEL=gpt-4o

# Gemini (only needed when INFERENCE_PROVIDER=gemini or JUDGE_PROVIDER=gemini)
GOOGLE_API_KEY=<your-google-key>
ADK_MODEL=gemini-2.5-flash-lite

CLUSTER_SUMMARY_ENABLED=true
```

Use `EchoAgent` (`DEFAULT_AGENT_CLS=evallakehouse.agents.echo_agent.EchoAgent`) to test without any API calls.

### 3. Start infrastructure

```bash
cd ops && ./start.sh
```

Starts Polaris, Kafka (KRaft, no Zookeeper), Postgres 16, Airflow, Trino, Superset, and both Spark streaming services. Creates Kafka topics `agent-traces` and `agent-metrics`. On first run, Docker builds the Spark image and downloads JARs (~2 min).

### 4. Install dependencies

```bash
cd .. && pipenv install && pipenv shell
```

### 5. Bootstrap Polaris metastore (one-time, fresh volume only)

```bash
cd ops && ./bootstrap_polaris.sh && cd ..
```

Creates `polaris_schema` tables in Postgres and seeds the `default-realm`. Skip if Postgres already has a `polaris_schema`. Polaris state persists across container restarts.

### 6. Setup Polaris catalog + Iceberg schema (one-time)

```bash
python setup_polaris.py && python -m evallakehouse.lakehouse.schema_init
```

Creates the `eval_catalog` catalog, `eval_user` principal, roles, and all 9 Iceberg tables under `polaris.analytics.*` in S3. Then restart Trino to pick up the new OAuth credentials:

```bash
cd ops && docker compose up -d --force-recreate trino && cd ..
```

### 7. Register Airflow DAGs

```bash
docker exec airflow airflow dags reserialize
docker exec airflow airflow dags unpause dataset_ingestion
docker exec airflow airflow dags unpause evaluation_run
docker exec airflow airflow dags unpause failure_clustering
```

### 8. Start the API

```bash
uvicorn evallakehouse.api.main:app --reload
```

Auto-creates the `jobs` table in Postgres on startup. Docs at http://localhost:8000/docs.

### 9. Ingest a dataset

```bash
docker exec airflow airflow dags trigger dataset_ingestion \
  --conf '{"dataset_id": "example_dataset", "version": "v1"}'
```

### 10. Run an experiment

```bash
curl -X POST http://localhost:8000/api/v1/experiments \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_id": "example_dataset",
    "dataset_version": "v1",
    "model_name": "gpt-4o",
    "model_version": "v1",
    "agent_version": "v1",
    "prompt_version": "v1",
    "retriever_version": "v1"
  }'
```

The agent is controlled by `DEFAULT_AGENT_CLS` in `ops/.env`. Override per-request with `agent_cls_path` in the JSON body.

### 11. Import Superset dashboards (one-time)

```bash
python setup_superset.py
```

Dashboards at http://localhost:8088 (admin/admin). Query engine: Trino at http://localhost:8081.

![Superset Dashboard](dashboard_screenshot.jpg)


## Iceberg Tables

All tables live under `polaris.analytics.*`, created by `schema_init` and queried via Trino using `iceberg.analytics.<table>`.

| Table | Populated by | Partitioned by |
|---|---|---|
| `dataset_cases` | `DatasetIngestion` (Spark) | `dataset_id`, `dataset_version` |
| `experiment_runs` | `ExperimentManager` | `dataset_id`, `model_name` |
| `case_results` | `ExperimentManager` | `run_id` |
| `metric_results` | `ExperimentManager` | `metric_name` |
| `agent_steps` | Spark Structured Streaming | `run_id` |
| `metric_events` | Spark Structured Streaming | `metric_name` |
| `tool_calls` | Agent (optional) | `run_id` |
| `failure_clusters` | `run_failure_clustering()` | — |
| `cluster_members` | `run_failure_clustering()` | `cluster_id` |

## REST API

```
POST   /api/v1/experiments            launch evaluation run
POST   /api/v1/datasets/ingest        ingest JSONL into Iceberg
POST   /api/v1/replay                 replay a stored trace with a new agent
POST   /api/v1/failure-clusters       trigger failure clustering
GET    /api/v1/jobs/{id}              poll async job status
GET    /api/v1/runs/{id}/results      case-level scores for a run
GET    /api/v1/runs/{id}/metrics      per-metric breakdown for a run
GET    /api/v1/leaderboard            avg correctness per model across all runs
GET    /api/v1/failure-clusters       list clusters ordered by size
DELETE /api/v1/admin/iceberg/clear    truncate Iceberg tables (dev/test)
```

All long-running endpoints return immediately with a `job_id`. Poll `GET /jobs/{id}` for completion.

## Built-in Agents

| Agent | Class | Use case |
|---|---|---|
| `OpenAIAgent` | `evallakehouse.agents.openai_agent.OpenAIAgent` | Default; uses `AGENT_MODEL` from `.env` |
| `GeminiAgent` | `evallakehouse.agents.gemini_agent.GeminiAgent` | Google ADK + Gemini via async streaming |
| `EchoAgent` | `evallakehouse.agents.echo_agent.EchoAgent` | Returns `[echo] <last user message>`; no API calls |
| `MockFailureAgent` | `evallakehouse.agents.mock_failure_agent.MockFailureAgent` | Hardcoded wrong answers; for testing failure clustering |

## Implementing a Custom Agent

Subclass `BaseAgent` and implement `run()`. Record `tokens_prompt` and `tokens_completion` on the assistant step so `tokens_used` is populated in `case_results`:

```python
from evallakehouse.agents.base import BaseAgent
from evallakehouse.datasets.models import EvalCase
from evallakehouse.trace_capture.recorder import TraceRecorder

class MyRAGAgent(BaseAgent):
    @property
    def version(self) -> str:
        return "rag_v1"

    def run(self, case: EvalCase, recorder: TraceRecorder) -> str:
        for turn in case.conversation:
            if turn.role == "user":
                recorder.record("user", role="user", content=turn.content)

        chunks = my_retriever.search(case.conversation[-1].content, top_k=3)
        recorder.record("retrieval", role="", content=str(chunks), context=chunks)

        resp = openai_client.chat.completions.create(model="gpt-4o", messages=[...])
        response = resp.choices[0].message.content
        recorder.record("assistant", role="assistant", content=response,
                        context=chunks,
                        tokens_prompt=resp.usage.prompt_tokens,
                        tokens_completion=resp.usage.completion_tokens)
        return response
```

Set `DEFAULT_AGENT_CLS=mypackage.agents.MyRAGAgent` in `ops/.env`, or pass `agent_cls_path` per experiment request.

## Switching to Gemini

```bash
# Inference
INFERENCE_PROVIDER=gemini
DEFAULT_AGENT_CLS=evallakehouse.agents.gemini_agent.GeminiAgent
ADK_MODEL=gemini-2.5-flash-lite
GOOGLE_API_KEY=<your-key>

# Judge
JUDGE_PROVIDER=gemini
DEEPEVAL_JUDGE_MODEL=gemini-2.5-flash-lite
```

## Failure Cluster Summaries

When `CLUSTER_SUMMARY_ENABLED=true`, each failure cluster is summarised by a Google ADK `LlmAgent`.

The MCP server exposes three tools: `get_case_count()`, `get_case_text(index)`, and `summarise_pattern(summary)`. The agent reads the cases and calls `summarise_pattern` to write a one-sentence failure pattern back to the `failure_clusters` Iceberg table.

Provider is controlled by `INFERENCE_PROVIDER` — `openai` uses `LiteLlm`, `gemini` uses ADK natively.

## Deterministic Replay

Re-run any past case with a new agent using the exact stored inputs:

```bash
curl -X POST http://localhost:8000/api/v1/replay \
  -H "Content-Type: application/json" \
  -d '{"original_run_id": "run_abc123", "case_id": "case_001",
       "agent_cls_path": "evallakehouse.agents.openai_agent.OpenAIAgent", "new_model": "gpt-4o"}'
```

Produces a new `replay_<12-hex>` run ID with a full trace in Iceberg, enabling direct model-vs-model comparison on identical inputs. Requires `agent_steps` to be populated by Spark Structured Streaming.

## Iceberg Time Travel

```sql
SELECT * FROM iceberg.analytics.case_results
FOR TIMESTAMP AS OF TIMESTAMP '2025-01-01 00:00:00 UTC';
```
