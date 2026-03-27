#!/usr/bin/env bash
# Start both Spark Structured Streaming jobs in background.
# Run from the project root: bash ops/start-spark-streaming.sh

set -e
cd "$(dirname "$0")/.."

IVY="$HOME/.ivy2/jars"
JARS="$IVY/org.apache.iceberg_iceberg-spark-runtime-3.5_2.12-1.5.0.jar,\
$IVY/org.apache.hadoop_hadoop-aws-3.3.4.jar,\
$IVY/software.amazon.awssdk_bundle-2.20.18.jar,\
$IVY/software.amazon.awssdk_url-connection-client-2.20.18.jar,\
$IVY/org.apache.spark_spark-sql-kafka-0-10_2.12-3.5.0.jar,\
$IVY/org.apache.spark_spark-token-provider-kafka-0-10_2.12-3.5.0.jar,\
$IVY/org.apache.kafka_kafka-clients-3.4.1.jar,\
$IVY/org.apache.commons_commons-pool2-2.11.1.jar,\
$IVY/org.lz4_lz4-java-1.8.0.jar,\
$IVY/org.xerial.snappy_snappy-java-1.1.10.3.jar"

PYTHONPATH="$(pwd)" spark-submit --jars "$JARS" \
  evallakehouse/spark_jobs/trace_ingestion.py &
TRACE_PID=$!
echo "trace_ingestion started (PID $TRACE_PID)"

PYTHONPATH="$(pwd)" spark-submit --jars "$JARS" \
  evallakehouse/spark_jobs/metrics_ingestion.py &
METRICS_PID=$!
echo "metrics_ingestion started (PID $METRICS_PID)"

echo "Both jobs running. Logs go to stdout. Ctrl+C to stop."
wait
