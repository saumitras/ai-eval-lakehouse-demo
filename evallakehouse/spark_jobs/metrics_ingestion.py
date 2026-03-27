"""
Spark Structured Streaming: agent-metrics Kafka topic → metric_events Iceberg table.
This is the real-time streaming path for live observability.
Final authoritative metric_results are written synchronously by ExperimentManager.
"""
from __future__ import annotations
from pyspark.sql.functions import col, from_json
from pyspark.sql.types import StructType, StructField, StringType, IntegerType, DoubleType
from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
from evallakehouse.config.settings import get_settings


METRIC_SCHEMA = StructType([
    StructField("run_id", StringType()),
    StructField("case_id", StringType()),
    StructField("step_id", IntegerType()),
    StructField("metric_name", StringType()),
    StructField("metric_value", DoubleType()),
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
        .option("subscribe", kafka.topic_metrics)
        .option("startingOffsets", "latest")
        .load()
    )

    parsed = (
        raw.select(from_json(col("value").cast("string"), METRIC_SCHEMA).alias("d"))
        .select("d.*")
    )

    query = (
        parsed.writeStream
        .format("iceberg")
        .outputMode("append")
        .option("path", ic.full_table("metric_events"))
        .option("checkpointLocation", f"s3a://{settings.s3.bucket}/checkpoints/metric_events")
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    run()
