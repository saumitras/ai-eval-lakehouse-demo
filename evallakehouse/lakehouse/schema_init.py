"""
Initialize all Iceberg tables in the eval lakehouse.
Run once: python -m evallakehouse.lakehouse.schema_init
"""
from __future__ import annotations
from pyspark.sql import SparkSession
from evallakehouse.config.settings import get_settings, IcebergConfig


def _ddl_statements(ic: IcebergConfig) -> list[str]:
    c = ic.catalog
    ns = ic.namespace
    return [
        f"CREATE NAMESPACE IF NOT EXISTS {c}.{ns}",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.datasets (
            dataset_id STRING,
            name STRING,
            version STRING,
            description STRING,
            owner STRING,
            tags ARRAY<STRING>,
            created_at TIMESTAMP
        ) USING ICEBERG PARTITIONED BY (version)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.dataset_cases (
            case_id STRING,
            dataset_id STRING,
            dataset_version STRING,
            metadata MAP<STRING, STRING>,
            conversation STRING,
            expected_behavior STRING,
            created_at TIMESTAMP
        ) USING ICEBERG PARTITIONED BY (dataset_id, dataset_version)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.experiment_runs (
            run_id STRING,
            dataset_id STRING,
            dataset_version STRING,
            model_name STRING,
            model_version STRING,
            agent_version STRING,
            prompt_version STRING,
            retriever_version STRING,
            metric_suite_version STRING,
            git_commit STRING,
            config STRING,
            run_timestamp TIMESTAMP
        ) USING ICEBERG PARTITIONED BY (dataset_id, model_name)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.agent_steps (
            run_id STRING,
            case_id STRING,
            step_id INT,
            step_type STRING,
            role STRING,
            content STRING,
            tool_name STRING,
            latency_ms INT,
            tokens_prompt INT,
            tokens_completion INT,
            context STRING,
            event_time TIMESTAMP
        ) USING ICEBERG PARTITIONED BY (run_id)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.tool_calls (
            run_id STRING,
            case_id STRING,
            step_id INT,
            tool_name STRING,
            arguments STRING,
            result STRING,
            latency_ms INT,
            success BOOLEAN
        ) USING ICEBERG PARTITIONED BY (run_id)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.metric_results (
            run_id STRING,
            case_id STRING,
            step_id INT,
            metric_name STRING,
            metric_value DOUBLE
        ) USING ICEBERG PARTITIONED BY (metric_name)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.metric_events (
            run_id STRING,
            case_id STRING,
            step_id INT,
            metric_name STRING,
            metric_value DOUBLE
        ) USING ICEBERG PARTITIONED BY (metric_name)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.case_results (
            run_id STRING,
            case_id STRING,
            correctness DOUBLE,
            faithfulness DOUBLE,
            latency_ms INT,
            tokens_used INT,
            pass_fail BOOLEAN
        ) USING ICEBERG PARTITIONED BY (run_id)""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.failure_clusters (
            cluster_id STRING,
            summary STRING,
            num_cases INT,
            embedding ARRAY<DOUBLE>,
            created_at TIMESTAMP
        ) USING ICEBERG""",

        f"""CREATE TABLE IF NOT EXISTS {c}.{ns}.cluster_members (
            cluster_id STRING,
            run_id STRING,
            case_id STRING
        ) USING ICEBERG PARTITIONED BY (cluster_id)""",
    ]


def init_schema(spark: SparkSession | None = None):
    from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
    settings = get_settings()
    catalog = IcebergCatalog(settings)
    spark = spark or catalog.get_or_create()

    for stmt in _ddl_statements(settings.iceberg):
        print(f"Executing: {stmt[:80]}...")
        spark.sql(stmt)

    print("Schema initialised.")


if __name__ == "__main__":
    init_schema()
