"""Ingest dataset JSONL files into Iceberg dataset_cases table."""
from __future__ import annotations
from datetime import datetime, timezone
from pyspark.sql import SparkSession
from pyspark.sql import Row
from evallakehouse.datasets.loader import load_dataset
from evallakehouse.config.settings import get_settings


def ingest_dataset(dataset_id: str, version: str, datasets_root: str = "datasets",
                   spark: SparkSession | None = None):
    settings = get_settings()
    if spark is None:
        from evallakehouse.catalog.iceberg_catalog import IcebergCatalog
        spark = IcebergCatalog(settings).get_or_create()

    cases = load_dataset(dataset_id, version, datasets_root)
    now = datetime.now(timezone.utc)

    rows = [
        Row(created_at=now, **c.to_dict())
        for c in cases
    ]

    df = spark.createDataFrame(rows)
    table = settings.iceberg.full_table("dataset_cases")
    df.writeTo(table).append()
    print(f"Ingested {len(rows)} cases into {table}")
