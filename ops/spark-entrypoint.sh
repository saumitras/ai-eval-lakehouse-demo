#!/bin/bash
set -e
envsubst < /opt/spark/conf/spark-defaults.conf.template > /opt/spark/conf/spark-defaults.conf
exec "$@"
