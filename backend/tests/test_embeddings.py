import numpy as np
from fastapi import HTTPException
import pytest

from app import documents
from app.embeddings import embed, encoder, windows


def test_overlap_and_page_numbers():
    tokenizer, _ = encoder()
    chunks = list(windows(tokenizer, ["cat " * 381, "", "Dog."]))
    assert [p for p, _, _ in chunks] == [1, 1, 1, 3]
    assert [len(ids) - 2 for _, _, ids in chunks] == [200, 200, 21, 2]
    assert chunks[-1][1] == "Dog."


def test_real_embeddings():
    passages = ["I write Python code", "I program in Python", "An orange fruit"]
    vectors = np.stack([np.frombuffer(data, "<f4") for _, _, data in embed(passages)])
    assert vectors.shape == (3, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]


def test_existing_document_and_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "index.db")
    with documents.database() as db:
        db.execute("""INSERT INTO documents(id, pages) VALUES ('old', '["", "Example"]')""")
    with monkeypatch.context() as patch:
        patch.setattr(documents, "embed", lambda pages: 1 / 0)
        with pytest.raises(HTTPException) as error:
            documents.index_document("old")
        assert error.value.status_code == 503
    assert documents.index_document("old") == {"chunk_count": 1}
    assert documents.index_document("old") == {"chunk_count": 1}
    with documents.database() as db:
        row = db.execute("SELECT page, passage, length(embedding) FROM chunks").fetchone()
        assert tuple(row) == (2, "Example", 1536)
    documents.delete("old")
    with documents.database() as db:
        assert db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
