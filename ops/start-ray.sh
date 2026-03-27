#!/bin/bash
set -e

# Starts a local Ray cluster and prints the dashboard URL.
# Run inside pipenv shell before starting the API.
# Ray will auto-connect via RAY_ADDRESS=auto in ops/.env

RAY_DASHBOARD_PORT=${RAY_DASHBOARD_PORT:-8265}

echo "Starting Ray head node..."
ray start --head \
  --dashboard-host=0.0.0.0 \
  --dashboard-port=${RAY_DASHBOARD_PORT} \
  --disable-usage-stats \
  --system-config='{"local_fs_capacity_threshold":0.999}'

echo ""
echo "Ray cluster ready:"
echo "  Dashboard: http://localhost:${RAY_DASHBOARD_PORT}"
echo ""
echo "To stop: ray stop"
