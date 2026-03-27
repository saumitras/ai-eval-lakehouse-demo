FROM apache/superset:6.0.0
USER root
RUN /usr/local/bin/pip3 install --no-cache-dir --target /app/.venv/lib/python3.10/site-packages sqlalchemy-trino
USER superset
