#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Starting eval-lakehouse services..."
docker compose down
docker compose --env-file .env up -d

echo "Waiting for services..."
sleep 15

echo "Creating Kafka topics..."
docker exec kafka /opt/kafka/bin/kafka-topics.sh --create --if-not-exists \
  --bootstrap-server localhost:9092 \
  --topic agent-traces --partitions 4 --replication-factor 1

docker exec kafka /opt/kafka/bin/kafka-topics.sh --create --if-not-exists \
  --bootstrap-server localhost:9092 \
  --topic agent-metrics --partitions 4 --replication-factor 1

echo ""
echo "Services ready:"
echo "  Polaris:          http://localhost:8181"
echo "  Kafka:            localhost:9092"
echo "  Airflow:          http://localhost:8080"
echo "  Postgres:         localhost:5432"
echo "  Spark streaming:  running in Docker (trace + metrics ingestion)"
echo ""
echo "Next steps:"
echo "  1. pipenv install && pipenv shell"
echo "  2. (first time only) ./ops/bootstrap_polaris.sh"
echo "  3. python setup_polaris.py && python -m evallakehouse.lakehouse.schema_init"
echo "  4. cd ops && docker compose up -d --force-recreate trino && cd .."
echo "  5. uvicorn evallakehouse.api.main:app --reload"
