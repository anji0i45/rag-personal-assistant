from heapq import nlargest
from operator import itemgetter

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from .documents import database
from .embeddings import MODEL, embed

router = APIRouter()


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=1000)
    document_id: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")
    top_k: int = Field(4, ge=1, le=10)


def ranked(rows, query, k):
    # Score batches of normalized vectors without loading document text.
    while batch := rows.fetchmany(256):
        matrix = np.frombuffer(b"".join(row[1] for row in batch), dtype="<f4").reshape(-1, 384)
        scores = np.einsum("ij,j->i", matrix, query)
        for i in np.argsort(-scores, kind="stable")[:k]:
            yield batch[i][0], float(scores[i].clip(-1, 1))


@router.post("/api/search")
def search(request: SearchRequest):
    try:
        vectors = list(embed([request.query]))
    except Exception as exc:
        raise HTTPException(503, "Cannot encode query. Check the local MiniLM files.") from exc
    if len(vectors) != 1:
        raise HTTPException(422, "Enter a question of 1 to 200 tokens.")
    query = np.frombuffer(vectors[0][2], dtype="<f4")
    sql = "SELECT rowid, embedding FROM chunks WHERE model=?"
    args = [MODEL]
    if request.document_id:
        sql += " AND document_id=?"
        args.append(request.document_id)
    with database() as db:
        db.execute("BEGIN")
        rows = db.execute(sql, args)
        best = nlargest(request.top_k, ranked(rows, query, request.top_k), key=itemgetter(1))
        hits = []
        for rowid, score in best:
            hit = db.execute("""SELECT c.document_id, d.name, c.page, c.position, c.passage
                                FROM chunks c JOIN documents d ON d.id=c.document_id
                                WHERE c.rowid=?""", (rowid,)).fetchone()
            hits.append(dict(hit, score=score))
        return hits
