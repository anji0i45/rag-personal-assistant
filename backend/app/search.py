import re
from typing import Literal
from heapq import nlargest
from operator import itemgetter

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from .documents import database, snapshot
import sqlite3
from contextlib import closing
from .rerank import rerank
from .embeddings import MODEL, embed

router = APIRouter()


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=1000)
    document_id: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")
    provider: Literal["upload", "drive", "slack", "notion"] | None = None
    retrieval: Literal["semantic", "hybrid", "reranked"] = "hybrid"
    top_k: int = Field(4, ge=1, le=10)


def ranked(rows, query, k):
    # Score batches of normalized vectors without loading document text.
    while batch := rows.fetchmany(256):
        matrix = np.frombuffer(b"".join(row[1] for row in batch), dtype="<f4").reshape(-1, 384)
        scores = np.einsum("ij,j->i", matrix, query)
        for i in np.argsort(-scores, kind="stable")[:k]:
            yield batch[i][0], float(scores[i].clip(-1, 1))


def keyword_ids(db, request):
    # Treat punctuation and FTS operators as user text, never as query syntax.
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", request.query.lower())))
    if not terms:
        return []
    match = " OR ".join(f'"{term}"' for term in terms)
    sql = """SELECT c.rowid FROM passage_fts
             JOIN passage_keys k ON k.id=passage_fts.rowid
             JOIN chunks c USING(document_id, position)
             WHERE passage_fts MATCH ? AND c.model=?"""
    args = [match, MODEL]
    if request.document_id:
        sql += " AND c.document_id=?"
        args.append(request.document_id)
    if request.provider:
        sql += " AND c.document_id IN (SELECT document_id FROM source_items WHERE provider=?)"
        args.append(request.provider)
    return [r[0] for r in db.execute(sql + " ORDER BY rank, c.rowid LIMIT 10", args)]


def fuse(semantic, keywords, limit):
    """Reciprocal rank fusion. Stable ties favor the earlier semantic match."""
    scores = {}
    for branch in (semantic, keywords):
        for rank, key in enumerate(branch, 1):
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
    return sorted(scores, key=scores.get, reverse=True)[:limit]


@router.post("/api/search")
def search(request: SearchRequest):
    try:
        vectors = list(embed([request.query]))
    except Exception as exc:
        raise HTTPException(503, "Cannot encode query. Check the local MiniLM files.") from exc
    if len(vectors) != 1:
        raise HTTPException(422, "Enter a question of 1 to 200 tokens.")
    query = np.frombuffer(vectors[0][2], dtype="<f4")
    with database() as db:
        snapshot(db)
        if isinstance(db, sqlite3.Connection):
            hits = sqlite_hits(db, request, query)
        else:
            from .postgres import retrieve
            hits = retrieve(db, request, query, MODEL, fuse)
    if request.retrieval == "reranked":
        try:
            hits = rerank(request.query, hits)
        except ValueError as exc:
            raise HTTPException(503, "Install the reranker weights or choose hybrid search.") from exc
    return hits[:request.top_k]


def sqlite_hits(db, request, query):
    sql = "SELECT rowid, embedding FROM chunks WHERE model=?"
    args = [MODEL]
    if request.document_id:
        sql += " AND document_id=?"
        args.append(request.document_id)
    if request.provider:
        sql += " AND document_id IN (SELECT document_id FROM source_items WHERE provider=?)"
        args.append(request.provider)
    with closing(db.execute(sql, args)) as rows:
        count = 10 if request.retrieval != "semantic" else request.top_k
        best = nlargest(count, ranked(rows, query, count), key=itemgetter(1))
        order = [key for key, _ in best]
        if request.retrieval != "semantic":
            order = fuse(order, keyword_ids(db, request), count if request.retrieval == "reranked" else request.top_k)
        hits = []
        for rowid in order:
            hit = db.execute("""SELECT c.document_id, d.name, c.page, c.position, c.passage, c.embedding, s.provider, s.original_url
                                FROM chunks c JOIN documents d ON d.id=c.document_id
                                LEFT JOIN source_items s ON s.document_id=c.document_id
                                WHERE c.rowid=?""", (rowid,)).fetchone()
            item = dict(hit)
            vector = np.frombuffer(item.pop("embedding"), dtype="<f4")
            item["score"] = float(np.clip(vector @ query, -1, 1))
            hits.append(item)
    return hits
