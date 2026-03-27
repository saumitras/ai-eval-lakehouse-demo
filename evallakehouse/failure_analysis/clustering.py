"""
Failure discovery: embed failing cases → HDBSCAN cluster → write to Iceberg.
"""
from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone

from evallakehouse.config.settings import get_settings


def _load_failing_cases(spark, ic, pass_threshold: float = 0.7) -> list[dict]:
    rows = (
        spark.table(ic.full_table("case_results"))
        .filter(f"correctness < {pass_threshold}")
        .select("run_id", "case_id", "correctness")
        .collect()
    )
    return [r.asDict() for r in rows]


def _load_case_content(spark, ic, case_ids: list[str]) -> dict[str, str]:
    if not case_ids:
        return {}
    ids_str = ", ".join(f"'{c}'" for c in case_ids)
    rows = (
        spark.table(ic.full_table("dataset_cases"))
        .filter(f"case_id IN ({ids_str})")
        .select("case_id", "conversation")
        .collect()
    )
    return {r.case_id: r.conversation for r in rows}


def _load_agent_responses(spark, ic, failing: list[dict]) -> dict[tuple, str]:
    pairs = " OR ".join(
        "(run_id = '{}' AND case_id = '{}')".format(f["run_id"], f["case_id"]) for f in failing
    )
    rows = (
        spark.table(ic.full_table("agent_steps"))
        .filter(f"role = 'assistant' AND ({pairs})")
        .orderBy("run_id", "case_id", "step_id")
        .collect()
    )
    result = {}
    for r in rows:
        result[(r.run_id, r.case_id)] = r.content
    return result


def run_failure_clustering(pass_threshold: float = 0.7, min_cluster_size: int = 2):
    from sentence_transformers import SentenceTransformer
    import hdbscan
    import numpy as np
    from pyspark.sql import Row
    from evallakehouse.catalog.iceberg_catalog import IcebergCatalog

    settings = get_settings()
    spark = IcebergCatalog(settings).get_or_create()
    ic = settings.iceberg

    failing = _load_failing_cases(spark, ic, pass_threshold)
    if not failing:
        print("No failing cases found.")
        return

    case_ids = [f["case_id"] for f in failing]
    content_map = _load_case_content(spark, ic, case_ids)

    agent_responses = _load_agent_responses(spark, ic, failing)

    texts = []
    for f in failing:
        conversation = content_map.get(f["case_id"], "")
        try:
            turns = json.loads(conversation)
            user_q = next((t["content"] for t in reversed(turns) if t.get("role") == "user"), "")
        except Exception:
            user_q = conversation
        agent_ans = agent_responses.get((f["run_id"], f["case_id"]), "(no response recorded)")
        texts.append(f"Q: {user_q}\nAgent answer: {agent_ans}\nCorrectness score: {f['correctness']}")


    model = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = model.encode(texts, show_progress_bar=False)

    clusterer = hdbscan.HDBSCAN(min_cluster_size=max(2, min_cluster_size), metric="euclidean")
    labels = clusterer.fit_predict(embeddings)

    # If all points are noise and dataset is small, treat all as one cluster
    if all(l == -1 for l in labels) and len(failing) >= 2:
        labels = [0] * len(failing)

    now = datetime.now(timezone.utc)
    clusters: dict[int, list[int]] = {}
    for idx, label in enumerate(labels):
        if label == -1:
            continue
        clusters.setdefault(label, []).append(idx)

    cluster_rows = []
    member_rows = []

    for label, indices in clusters.items():
        cluster_id = f"cluster_{uuid.uuid4().hex[:8]}"
        centroid = embeddings[indices].mean(axis=0).tolist()
        if settings.cluster_summary.enabled:
            from evallakehouse.llm_utils.adk_summary import generate_cluster_summary_adk
            cluster_texts = [texts[i] for i in indices]
            adk_model = f"openai/{settings.agent.model}" if settings.agent.inference_provider == "openai" else settings.agent.adk_model
            summary = generate_cluster_summary_adk(cluster_texts, adk_model)
        else:
            summary = f"Cluster {label}: {len(indices)} cases"

        cluster_rows.append(Row(
            cluster_id=cluster_id,
            summary=summary,
            num_cases=len(indices),
            embedding=centroid,
            created_at=now,
        ))
        for i in indices:
            member_rows.append(Row(
                cluster_id=cluster_id,
                run_id=failing[i]["run_id"],
                case_id=failing[i]["case_id"],
            ))

    if cluster_rows:
        spark.createDataFrame(cluster_rows).writeTo(ic.full_table("failure_clusters")).append()
        spark.createDataFrame(member_rows).writeTo(ic.full_table("cluster_members")).append()
        print(f"Wrote {len(cluster_rows)} clusters, {len(member_rows)} members.")
