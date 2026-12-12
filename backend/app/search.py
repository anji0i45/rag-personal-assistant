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


def ranked(rows, query):
    # Both vectors have unit length, so their dot product is cosine similarity.
    for row in rows:
        vector = np.frombuffer(row["embedding"], dtype="<f4")
        score = float(vector @ query)
        yield {key: row[key] for key in row.keys() if key != "embedding"} | {
            "score": max(-1.0, min(1.0, score))
        }


@router.post("/api/search")
def search(request: SearchRequest):
    try:
        vectors = list(embed([request.query]))
    except Exception as exc:
        raise HTTPException(503, "Cannot encode query. Check the local MiniLM files.") from exc
    if len(vectors) != 1:
        raise HTTPException(422, "Enter a question of 1 to 200 tokens.")
    query = np.frombuffer(vectors[0][2], dtype="<f4")
    sql = """SELECT c.document_id, d.name, c.page, c.position, c.passage, c.embedding
             FROM chunks c JOIN documents d ON d.id=c.document_id WHERE c.model=?"""
    args = [MODEL]
    if request.document_id:
        sql += " AND c.document_id=?"
        args.append(request.document_id)
    with database() as db:
        rows = db.execute(sql, args)
        return nlargest(request.top_k, ranked(rows, query), key=itemgetter("score"))
