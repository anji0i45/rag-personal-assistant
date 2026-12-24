import os
from uuid import uuid4

import pytest
from app import documents, search


@pytest.fixture
def pg(monkeypatch):
    dsn = os.getenv("PETAL_TEST_DSN")
    if not dsn:
        pytest.skip("Set PETAL_TEST_DSN for pgvector tests")
    from app import postgres
    schema = "test_" + uuid4().hex
    original = postgres.connect
    with original(dsn) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"CREATE SCHEMA {schema}")

    def isolated(url):
        conn = original(url)
        # PGlite reuses a single session across client connections.
        conn.prepare_threshold = None
        conn.execute(f"SET search_path TO {schema}, public")
        conn.commit()
        return conn

    try:
        monkeypatch.setattr(postgres, "connect", isolated)
        with isolated(dsn) as conn:
            postgres.initialize(conn)
        monkeypatch.setattr(documents, "POSTGRES_DSN", dsn)
        yield
    finally:
        with original(dsn) as conn:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_retrieval(pg):
    import io
    from fastapi import UploadFile
    info = documents.upload(UploadFile(io.BytesIO(b"Orchid policy 2026"), filename="policy.txt"))
    assert info["chunk_count"] == 1
    assert documents.documents()[0]["id"] == info["id"]
    request = search.SearchRequest(query="Orchid", provider="upload", document_id=info["id"])
    assert search.search(request)[0]["passage"] == "Orchid policy 2026"
    assert not search.search(request.model_copy(update={"provider": "drive"}))
    documents.delete(info["id"])
    assert not search.search(request)


@pytest.mark.skipif(not os.getenv("PETAL_COMPARE"), reason="Optional handbook benchmark")
def test_handbook(pg):
    from compare_retrieval import compare
    results = compare()
    for mode, report in results.items():
        print(mode, report["all_required_pages_at_4"], report["median_search_ms"])
    assert results["hybrid"]["all_required_pages_at_4"] == 9


def test_import(pg, tmp_path, monkeypatch):
    from app import chats, import_library
    path = tmp_path / "library.db"
    with monkeypatch.context() as patch:
        patch.setattr(documents, "POSTGRES_DSN", None)
        patch.setattr(documents, "DATABASE", path)
        with documents.database() as db:
            db.execute("INSERT INTO documents(id,name) VALUES ('a','demo.pdf')")
            db.execute("INSERT INTO chunks VALUES ('a',0,7,'sample',?,?)",
                       (bytes(1536), search.MODEL))
            db.execute("INSERT INTO chats VALUES ('x','saved',5)")
            db.execute("INSERT INTO turns VALUES (5,'x','q','a',NULL,'')")
            db.execute("INSERT INTO citations VALUES (5,'a',0)")
    dsn = documents.POSTGRES_DSN
    assert import_library.copy_library(path, dsn)["chunks"] == 1
    with pytest.raises(ValueError, match="empty"):
        import_library.copy_library(path, dsn)
    assert chats.history("x")["turns"][0]["sources"][0]["page"] == 7
    documents.delete("a")
    assert chats.history("x")["turns"][0]["sources"][0]["page"] is None
