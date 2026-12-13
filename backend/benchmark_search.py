from app import documents, search
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
import numpy as np

if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        documents.DATABASE = Path(tmp) / "demo.db"
        rng = np.random.default_rng(9)
        vectors = rng.normal(size=(4000,384)).astype("<f4")
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        with documents.database() as db:
            db.execute("INSERT INTO documents(id,name) VALUES ('example','test.txt')")
            db.executemany("INSERT INTO chunks VALUES ('example',?,1,?,?,?)",
                           ((i,'example '*100,v.tobytes(),search.MODEL) for i,v in enumerate(vectors)))
        search.embed = lambda _: [(1, "query", vectors[123].tobytes())]
        times = []
        for _ in range(11):
            start = perf_counter()
            results = search.search(search.SearchRequest(query="query"))
            times.append(1000*(perf_counter()-start))
        print("ranking ms", median(times[1:]), [r["position"] for r in results])
