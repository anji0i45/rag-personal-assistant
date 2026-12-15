"""Run from backend with python compare_retrieval.py. No Ollama or private data needed."""
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi import UploadFile

from app import documents, search

FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "field-test"
# Page labels from the handbook answer key, used only for scoring after retrieval.
REQUIRED = {1: {59}, 2: {8}, 3: {57}, 4: {10, 57}, 5: {12, 58}, 6: {34, 35},
            7: {55}, 8: {12, 58}, 10: {21}}


def compare():
    pdf = FIXTURES / "Linden-Loop-2026.pdf"
    with pdf.open("rb") as file:
        info = documents.upload(UploadFile(file, filename=pdf.name))
    rows = []
    for name in ("observations.json", "second.json"):
        fixture = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
        if info["id"] != fixture["upload"]["id"]:
            raise ValueError("Benchmark PDF differs from the recorded handbook.")
        rows.extend(fixture["cases"])

    results = {}
    for mode in ("semantic", "hybrid", "reranked"):
        pages = {}
        timings = []
        for row in rows:
            request = search.SearchRequest(query=row["q"], retrieval=mode)
            start = perf_counter()
            hits = search.search(request)
            timings.append(1000 * (perf_counter() - start))
            pages[row["n"]] = [hit["page"] for hit in hits]
        results[mode] = {
            "query_count": len(rows),
            "answerable": len(REQUIRED),
            "all_required_pages_at_4": sum(required.issubset(pages[n])
                                           for n, required in REQUIRED.items()),
            "median_search_ms": round(median(timings), 2),
            "ranked_pages": pages,
        }
    return results


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        documents.DATABASE = Path(tmp) / "benchmark.db"
        print(json.dumps(compare(), indent=2))
