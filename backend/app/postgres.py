"""PostgreSQL storage for Petal's existing document and chat operations."""
import os
from pathlib import Path

import numpy as np
import psycopg


class Row(dict):
    """Support both column names and positional reads used by application queries."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def rows(cursor):
    names = [column.name for column in cursor.description or ()]
    return lambda values: Row(zip(names, values))


def vector(raw):
    values = np.frombuffer(raw, dtype="<f4")
    if values.shape != (384,) or not np.isfinite(values).all():
        raise ValueError("Expected 384 finite embedding values")
    return str(values.tolist())


class Postgres:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=()):
        # Shared application queries use qmark placeholders and bound parameters.
        return self.connection.execute(sql.replace("?", "%s"), args)

    def insert_chunks(self, chunks):
        with self.connection.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO chunks(document_id,position,page,passage,embedding,model)
                   VALUES (%s,%s,%s,%s,%s::vector,%s)""",
                ((doc, pos, page, passage, vector(raw), model)
                 for doc, pos, page, passage, raw, model in chunks),
            )


def dsn():
    url = os.getenv("PETAL_DATABASE_URL")
    if not url:
        raise RuntimeError("Set PETAL_DATABASE_URL to a PostgreSQL database with pgvector.")
    return url


def connect(dsn):
    options = {}
    password_file = os.getenv("PETAL_DB_PASSWORD_FILE")
    if password_file:
        options["password"] = Path(password_file).read_text().strip()
    return psycopg.connect(dsn, row_factory=rows, connect_timeout=5, **options)


def initialize(connection):
    connection.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))

    if os.getenv("PETAL_HNSW") == "1":
        connection.execute("""CREATE INDEX IF NOT EXISTS chunks_hnsw ON chunks
                              USING hnsw (embedding vector_cosine_ops)""")


def retrieve(db, request, query, model, fuse):
    import re

    filters = ["c.model=?"]
    args = [model]
    if request.document_id:
        filters.append("c.document_id=?")
        args.append(request.document_id)
    if request.provider:
        filters.append("EXISTS (SELECT 1 FROM source_items s WHERE s.document_id=c.document_id AND s.provider=?)")
        args.append(request.provider)
    where = " AND ".join(filters)
    encoded = vector(query)
    count = request.top_k if request.retrieval == "semantic" else 10
    # Filtered searches stay exact so restrictive scopes cannot starve results.
    approximate = not (request.provider or request.document_id) and os.getenv("PETAL_HNSW") == "1"
    ordering = "c.embedding <=> ?::vector" if approximate else "(c.embedding <=> ?::vector) + 0, c.rowid"
    order = [row[0] for row in db.execute(
        f"""SELECT c.rowid FROM chunks c WHERE {where}
            ORDER BY {ordering} LIMIT ?""", [*args, encoded, count])]
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", request.query.lower())))
    if request.retrieval != "semantic" and terms:
        keywords = [row[0] for row in db.execute(
            f"""SELECT c.rowid FROM chunks c, to_tsquery('simple', ?) AS q
                WHERE {where} AND c.keywords @@ q
                ORDER BY ts_rank_cd(c.keywords, q) DESC, c.rowid LIMIT 10""",
            [" | ".join(terms), *args])]
        order = fuse(order, keywords, count if request.retrieval == "reranked" else request.top_k)
    if not order:
        return []
    return [dict(row) for row in db.execute(
        """SELECT c.document_id,d.name,c.page,c.position,c.passage,s.provider,s.original_url,
                  1 - (c.embedding <=> ?::vector) AS score
           FROM unnest(?::bigint[]) WITH ORDINALITY AS hits(id, rank)
           JOIN chunks c ON c.rowid=hits.id JOIN documents d ON d.id=c.document_id
           LEFT JOIN LATERAL (
               SELECT provider,original_url FROM source_items WHERE document_id=c.document_id
               ORDER BY (provider=?::text) DESC, provider, external_id LIMIT 1
           ) s ON true ORDER BY hits.rank""", (encoded, order, request.provider))]
