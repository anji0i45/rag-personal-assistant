from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from .documents import database, snapshot
from .postgres import retrieve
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
    with database() as db:
        snapshot(db)
        hits = retrieve(db, request, vectors[0][2], MODEL, fuse)
    if request.retrieval == "reranked":
        try:
            hits = rerank(request.query, hits)
        except ValueError as exc:
            raise HTTPException(503, "Install the reranker weights or choose hybrid search.") from exc
    return hits[:request.top_k]
