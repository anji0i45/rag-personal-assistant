"""Postgres owns pending uploads. A lease lets another worker recover after a crash."""
import json
from fastapi import HTTPException
from . import documents as docs


def process_one():
    with docs.database() as db:
        db.execute("""UPDATE index_jobs SET state='failed', error='Worker interrupted. Retry indexing.'
                      WHERE state='processing' AND due <= now() AND attempts >= 3""")
        job = db.execute("""
            UPDATE index_jobs SET state='processing', attempts=attempts+1,
                due=now()+interval '15 minutes', error=NULL
            WHERE job_id=(SELECT job_id FROM index_jobs
                WHERE state <> 'failed' AND due <= now() AND attempts < 3
                ORDER BY due, job_id LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING document_id,job_id,attempts""").fetchone()
        if not job:
            return
        doc = db.execute("SELECT name,original,pages FROM documents WHERE id=?",
                         (job["document_id"],)).fetchone()
    if not doc:
        return
    key = (job["job_id"], job["attempts"])
    ident = job["document_id"]
    try:
        pages = json.loads(doc["pages"] or "[]") or docs.extract(doc["name"], doc["original"])
        with docs.INDEX_LOCK:
            chunks = list(docs.embed(pages))
        if not chunks:
            raise HTTPException(422, "No searchable text found.")
        with docs.database() as db:
            if not db.execute("SELECT id FROM documents WHERE id=? FOR UPDATE", (ident,)).fetchone():
                return
            # Discard late results after deletion, re-upload or lease expiry.
            if not db.execute("""DELETE FROM index_jobs WHERE job_id=? AND attempts=?
                                 AND state='processing'""", key).rowcount:
                return
            db.execute("UPDATE documents SET pages=?, page_count=? WHERE id=?",
                       (json.dumps(pages), len(pages), ident))
            db.execute("DELETE FROM chunks WHERE document_id=?", (ident,))
            db.insert_chunks((ident, i, page, text, vector, docs.MODEL)
                             for i, (page, text, vector) in enumerate(chunks))
    except Exception as exc:
        invalid = isinstance(exc, HTTPException) and 400 <= exc.status_code < 500
        retry = not invalid and job["attempts"] < 3
        message = exc.detail if invalid else "Indexing failed. Check the local models and retry."
        with docs.database() as db:
            db.execute("""UPDATE index_jobs SET state=?, error=?,
                          due=now()+interval '10 seconds' * attempts
                          WHERE job_id=? AND attempts=? AND state='processing'""",
                       ("retry" if retry else "failed", message, *key))
