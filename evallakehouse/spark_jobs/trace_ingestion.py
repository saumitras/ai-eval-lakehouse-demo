"""
Spark Structured Streaming: agent-traces topic → agent_steps Iceberg table.
Run: spark-submit evallakehouse/spark_jobs/trace_ingestion.py
"""
from __future__ import annotations
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, to_timestamp
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType, LongType
)
from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
from evallakehouse.config.settings import get_settings


TRACE_SCHEMA = StructType([
    StructField("run_id", StringType()),
    StructField("case_id", StringType()),
    StructField("step_id", IntegerType()),
    StructField("step_type", StringType()),
    StructField("role", StringType()),
    StructField("content", StringType()),
    StructField("tool_name", StringType()),
    StructField("latency_ms", IntegerType()),
    StructField("tokens_prompt", IntegerType()),
    StructField("tokens_completion", IntegerType()),
    StructField("context", StringType()),
    StructField("event_time", StringType()),
])


def run():
    settings = get_settings()
    spark = IcebergCatalog(settings).get_or_create()
    kafka = settings.kafka
    ic = settings.iceberg

    raw = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", kafka.bootstrap_servers)
        .option("subscribe", kafka.topic_traces)
        .option("startingOffsets", "earliest")
        .load()
    )

    parsed = (
        raw.select(from_json(col("value").cast("string"), TRACE_SCHEMA).alias("d"))
        .select("d.*")
        .withColumn("event_time", to_timestamp("event_time"))
    )

    query = (
        parsed.writeStream
        .format("iceberg")
        .outputMode("append")
        .option("path", ic.full_table("agent_steps"))
        .option("checkpointLocation", f"s3a://{settings.s3.bucket}/checkpoints/agent_steps")
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    run()
