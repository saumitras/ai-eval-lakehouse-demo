"""
Postgres-backed async job tracker.

Schema (auto-created on startup):
    jobs(job_id TEXT PK, status TEXT, result JSONB, error TEXT, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)

Status values: running | completed | failed
"""
from __future__ import annotations
import json
import logging
import uuid
from contextlib import contextmanager
from typing import Any

import psycopg2
from psycopg2 import pool as pg_pool

logger = logging.getLogger(__name__)

_pool: pg_pool.ThreadedConnectionPool | None = None

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id      TEXT PRIMARY KEY,
    status      TEXT        NOT NULL DEFAULT 'running',
    result      JSONB,
    error       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS jobs_status_idx ON jobs (status);
"""


def init_pool(dsn: str, minconn: int = 1, maxconn: int = 10) -> None:
    global _pool
    _pool = pg_pool.ThreadedConnectionPool(minconn, maxconn, dsn)
    logger.info("Postgres job pool initialised (min=%d max=%d)", minconn, maxconn)
    _ensure_schema()


def close_pool() -> None:
    if _pool:
        _pool.closeall()
        logger.info("Postgres job pool closed")


@contextmanager
def _conn():
    if _pool is None:
        raise RuntimeError("Job store not initialised — call init_pool() first")
    conn = _pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def _ensure_schema() -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_CREATE_TABLE)
    logger.info("jobs table ready")


def create_job() -> str:
    job_id = uuid.uuid4().hex
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO jobs (job_id, status) VALUES (%s, 'running')",
                (job_id,),
            )
    logger.debug("Job created: %s", job_id)
    return job_id


def complete_job(job_id: str, result: Any = None) -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE jobs SET status='completed', result=%s, updated_at=NOW() WHERE job_id=%s",
                (json.dumps(result), job_id),
            )
    logger.info("Job completed: %s", job_id)


def fail_job(job_id: str, error: str) -> None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE jobs SET status='failed', error=%s, updated_at=NOW() WHERE job_id=%s",
                (error, job_id),
            )
    logger.warning("Job failed: %s — %s", job_id, error)


def get_job(job_id: str) -> dict | None:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, result, error FROM jobs WHERE job_id=%s",
                (job_id,),
            )
            row = cur.fetchone()
    if row is None:
        return None
    status, result, error = row
    return {"status": status, "result": result, "error": error}
