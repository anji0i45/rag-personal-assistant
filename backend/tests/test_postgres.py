import os
import sqlite3
from contextlib import closing
from app.migrations import migrate

import pytest
from app import documents, search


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
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, name TEXT, size INTEGER,
            page_count INTEGER, pages TEXT, original BLOB
        )""")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS chunks (
            document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
            position INTEGER, page INTEGER, passage TEXT,
            embedding BLOB NOT NULL CHECK(length(embedding) = 1536), model TEXT,
            PRIMARY KEY(document_id, position)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS chats (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, latest INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS turns (
            id INTEGER PRIMARY KEY, chat_id TEXT REFERENCES chats(id) ON DELETE CASCADE,
            question TEXT NOT NULL, answer TEXT NOT NULL, scope TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS citations (
            turn_id INTEGER REFERENCES turns(id) ON DELETE CASCADE,
            document_id TEXT, position INTEGER,
            FOREIGN KEY(document_id, position) REFERENCES chunks(document_id, position)
            ON DELETE SET NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat_id, id)")
        db.execute("CREATE INDEX IF NOT EXISTS refs_by_turn ON citations(turn_id)")
        db.execute("CREATE INDEX IF NOT EXISTS refs_by_chunk ON citations(document_id, position)")
        migrate(db)
        db.execute("INSERT INTO documents(id,name) VALUES ('a','demo.pdf')")
        db.execute("INSERT INTO chunks VALUES ('a',0,7,'sample',?,?)",
                   (bytes(1536), search.MODEL))
        db.execute("INSERT INTO chats VALUES ('x','saved',5)")
        db.execute("INSERT INTO turns VALUES (5,'x','q','a',NULL,'')")
        db.execute("INSERT INTO citations VALUES (5,'a',0)")
    dsn = os.environ["PETAL_TEST_DSN"]
    assert import_library.copy_library(path, dsn)["chunks"] == 1
    with pytest.raises(ValueError, match="empty"):
        import_library.copy_library(path, dsn)
    assert chats.history("x")["turns"][0]["sources"][0]["page"] == 7
    documents.delete("a")
    assert chats.history("x")["turns"][0]["sources"][0]["page"] is None
