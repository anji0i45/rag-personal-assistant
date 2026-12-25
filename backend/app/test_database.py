"""Isolate tests and benchmarks in disposable PostgreSQL schemas."""
import os
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4


@contextmanager
def temporary_database():
    dsn = os.environ["PETAL_TEST_DSN"]
    from app import postgres
    schema = "test_" + uuid4().hex
    original = postgres.connect
    with original(dsn) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.execute(f"SET LOCAL search_path TO {schema}, public")
        postgres.initialize(conn)

    def isolated(url):
        conn = original(url)
        # PGlite reuses a single session across client connections.
        conn.prepare_threshold = None
        conn.execute(f"SET search_path TO {schema}, public")
        conn.commit()
        return conn

    try:
        with patch.object(postgres, "connect", isolated), patch.dict(os.environ, PETAL_DATABASE_URL=dsn):
            yield
    finally:
        with original(dsn) as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
