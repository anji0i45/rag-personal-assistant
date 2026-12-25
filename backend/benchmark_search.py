"""Measure exact and HNSW nearest-neighbour search on the same synthetic data."""
import os
from time import perf_counter
from statistics import median
from unittest.mock import patch

import numpy as np

from app import documents, postgres, search
from app.test_database import temporary_database


def benchmark(size=10000, queries=30):
    rng = np.random.default_rng(9)
    vectors = rng.normal(size=(size + queries, 384)).astype("<f4")
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    request = search.SearchRequest(query="benchmark", retrieval="semantic", top_k=10)
    with patch.dict(os.environ, PETAL_HNSW="0"), temporary_database(), documents.database() as db:
        db.execute("INSERT INTO documents(id,name) VALUES ('demo','test.txt')")
        db.insert_chunks(("demo", i, 1, "sample", v.tobytes(), search.MODEL)
                         for i, v in enumerate(vectors[:size]))
        db.execute("ANALYZE chunks")
        reference = []
        for mode in ("exact", "hnsw"):
            if mode == "hnsw":
                os.environ["PETAL_HNSW"] = "1"
                postgres.initialize(db.connection)
                plan = db.execute("EXPLAIN SELECT rowid FROM chunks ORDER BY embedding <=> ?::vector LIMIT 10",
                                  (postgres.vector(vectors[-1].tobytes()),))
                print([r[0] for r in plan if "Scan" in r[0]], flush=True)
            times, recall = [], []
            for i, v in enumerate(vectors[size:]):
                start = perf_counter()
                hits = postgres.retrieve(db, request, v.tobytes(), search.MODEL, search.fuse)
                times.append(1000 * (perf_counter() - start))
                ids = {hit["position"] for hit in hits}
                if mode == "exact":
                    reference.append(ids)
                recall.append(len(reference[i] & ids) / 10)
            print(mode, size, queries, "median_ms", round(median(times), 2),
                  "recall@10", round(np.mean(recall), 4), flush=True)


if __name__ == "__main__":
    benchmark()
