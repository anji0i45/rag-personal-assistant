import sqlite3

import pytest

from app import documents, migrations, search


def test_upgrade_and_keyword_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "library.db")
    with monkeypatch.context() as patch:
        patch.setattr(migrations, "STEPS", ())
        with documents.database() as db:
            db.execute("INSERT INTO documents(id, name) VALUES ('a', 'old.pdf')")
            db.execute("INSERT INTO chunks VALUES ('a',0,1,'Orchid',?,?)",
                       (bytes(1536), search.MODEL))
            db.execute("INSERT INTO chats(id,title) VALUES ('one','saved')")
    with documents.database() as db:
        assert db.execute("SELECT provider FROM source_items").fetchone()[0] == "upload"
        assert db.execute("SELECT title FROM chats").fetchone()[0] == "saved"
        db.execute("INSERT INTO source_items VALUES ('drive','abc','item','a',NULL,NULL,NULL,NULL)")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO source_items SELECT * FROM source_items")
    with documents.database() as db:
        assert db.execute("SELECT count(*) FROM source_items").fetchone()[0] == 2
        def find(term):
            return search.keyword_ids(db, search.SearchRequest(query=term))
        assert find('Orchid')
        assert not find('"*():')
        db.execute("UPDATE chunks SET passage='Marigold'")
        assert not find('Orchid') and find('Marigold')
        db.execute("DELETE FROM documents")
        assert not find('Marigold')
        assert not db.execute("SELECT * FROM source_items").fetchall()
        db.execute("INSERT INTO passage_fts(passage_fts,rank) VALUES('integrity-check',1)")


def test_hybrid_recovers_keyword_only_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "search.db")
    with documents.database() as db:
        for i in range(12):
            key = f"{i:064x}"
            db.execute("INSERT INTO documents(id,name) VALUES (?,?)", (key,str(i)))
            db.execute("INSERT INTO chunks VALUES (?,0,1,?,?,?)",
                       (key, 'ORC-7142' if i == 11 else 'other', bytes(1536), search.MODEL))
    q = search.SearchRequest(query="ORC-7142", top_k=4)
    assert search.search(q)[1]["name"] == "11"
    assert all(h["name"] != "11" for h in search.search(q.model_copy(update={"retrieval":"semantic"})))
    assert [h["name"] for h in search.search(q.model_copy(update={"document_id":"0"*64}))] == ["0"]
    assert search.fuse([1,2,3], [3,1], 3) == [1,3,2]


def test_failed_upgrade_rolls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "broken.db")

    def broken(db):
        raise RuntimeError("Simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(migrations, "STEPS", (migrations.sources, broken))
        with pytest.raises(RuntimeError, match="interruption"):
            with documents.database():
                pytest.fail("Partially upgraded database exposed")
    with documents.database() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(migrations.STEPS)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
