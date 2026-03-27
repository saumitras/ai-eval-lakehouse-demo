#!/bin/bash
# Bootstrap Polaris metastore schema and root credentials.
# Run ONCE after the very first `start.sh` on a fresh Postgres volume.
# Safe to re-run — will error if realm already exists (harmless).
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/.env"

POSTGRES_USER="${POSTGRES_USER:-airflow}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-airflow}"
POLARIS_DB="${POLARIS_DB:-polaris}"

echo "Bootstrapping Polaris metastore (schema + realm)..."

docker run --rm --network host \
  -e POLARIS_PERSISTENCE_TYPE=relational-jdbc \
  -e QUARKUS_DATASOURCE_USERNAME="$POSTGRES_USER" \
  -e QUARKUS_DATASOURCE_PASSWORD="$POSTGRES_PASSWORD" \
  -e QUARKUS_DATASOURCE_JDBC_URL="jdbc:postgresql://localhost:5432/$POLARIS_DB" \
  apache/polaris-admin-tool:1.3.0-incubating \
  bootstrap \
  --realm default-realm \
  --credential "default-realm,${POLARIS_ROOT_CLIENT_ID},${POLARIS_ROOT_CLIENT_SECRET}" \
  -v 3

echo "✓ Polaris bootstrap complete."
echo ""
echo "Next: python setup_polaris.py && python -m evallakehouse.lakehouse.schema_init"
