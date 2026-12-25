from io import BytesIO
from fastapi import UploadFile
from app import documents as docs, jobs


def queue(data=b"Orchid policy"):
    return docs.upload(UploadFile(BytesIO(data), filename="policy.txt"), background=True)["id"]


def test_queue_and_recovery():
    ident = queue()
    assert docs.documents()[0]["state"] == "queued"
    with docs.database() as db:
        db.execute("UPDATE index_jobs SET state='processing', attempts=1")
    jobs.process_one()
    assert docs.preview(ident)[0]["text"] == "Orchid policy"
    assert docs.documents()[0]["chunk_count"] == 1
    assert "state" not in docs.documents()[0]


def test_retries(monkeypatch):
    ident = queue()
    with monkeypatch.context() as patch:
        patch.setattr(docs, "embed", lambda pages: 1/0)
        for expected in ("retry", "retry", "failed"):
            with docs.database() as db:
                db.execute("UPDATE index_jobs SET due=now()")
            jobs.process_one()
            assert docs.documents()[0]["state"] == expected
    docs.index_document(ident, background=True)
    jobs.process_one()
    assert docs.documents()[0]["chunk_count"] == 1


def test_invalid_and_deleted():
    ident = queue(b"bad\x00text")
    jobs.process_one()
    assert docs.documents()[0]["state"] == "failed"
    docs.delete(ident)
    docs.delete(queue())
    jobs.process_one()
    assert not docs.documents()
