import pytest
from app import documents, search


def test_keyword_lifecycle():
    with documents.database() as db:
        db.execute("INSERT INTO documents(id) VALUES ('a')")
        db.insert_chunks([("a", 0, 1, "orchid", bytes(1536), search.MODEL)])
        sql = "SELECT 1 FROM chunks WHERE keywords @@ plainto_tsquery('simple', ?)"
        assert db.execute(sql, ("orchid",)).fetchone()
        db.execute("UPDATE chunks SET passage='rose'")
        assert not db.execute(sql, ("orchid",)).fetchone()
        assert db.execute(sql, ("rose",)).fetchone()
        db.execute("DELETE FROM documents")
        assert not db.execute(sql, ("rose",)).fetchone()


def test_hybrid_recovers_keyword_only_hit(tmp_path, monkeypatch):
    with documents.database() as db:
        for i in range(12):
            key = f"{i:064x}"
            db.execute("INSERT INTO documents(id,name) VALUES (?,?)", (key,str(i)))
            text = "ORC-7142" if i == 11 else "other"
            db.insert_chunks([(key, 0, 1, text, bytes(1536), search.MODEL)])
    q = search.SearchRequest(query="ORC-7142", top_k=4)
    assert search.search(q)[1]["name"] == "11"
    assert all(h["name"] != "11" for h in search.search(q.model_copy(update={"retrieval":"semantic"})))
    assert [h["name"] for h in search.search(q.model_copy(update={"document_id":"0"*64}))] == ["0"]
    assert search.fuse([1,2,3], [3,1], 3) == [1,3,2]


def test_transaction_rollback():
    with pytest.raises(RuntimeError):
        with documents.database() as db:
            db.execute("INSERT INTO documents(id) VALUES ('a')")
            raise RuntimeError()
    with documents.database() as db:
        assert not db.execute("SELECT 1 FROM documents").fetchone()
