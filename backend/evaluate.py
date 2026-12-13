"""Run from backend with python evaluate.py. All content is synthetic."""
import argparse
import json
import re
from io import BytesIO
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi import UploadFile
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

from app import answers, documents, embeddings
from app.search import search

FILES = {
    "team.pdf": [
        "Mira Rao joined Juniper Field Labs in April 2023.",
        "Mira Rao uses Python and SQL for inventory forecasting.",
        "Ravi Shah joined Juniper Field Labs in July 2021.",
        "Ravi Shah uses Rust to develop embedded software.",
    ],
    "operations.pdf": [
        "The Willow warehouse is in Pune. Its manager is Kavya Sen.",
        "The Birch warehouse is in Jaipur. Its manager is Adil Khan.",
        "Project Coral reduced stockouts by 12 percent during the pilot.",
        "Project Iris reduced shipping costs by 18 percent.",
    ],
    "library.txt": ["The library closes on Fridays. Visitors can borrow six books."],
    "travel.txt": ["The annual engineering retreat takes place in Mysuru."],
}
# Each answerable case has exactly one supporting page.
CASES = [
    ("When did Mira Rao start working at Juniper Field Labs?", "team.pdf", 1, ["April", "2023"]),
    ("Which tools does Mira use for forecasting?", "team.pdf", 2, ["Python", "SQL"]),
    ("When was Ravi Shah hired?", "team.pdf", 3, ["July", "2021"]),
    ("Which programming language does Ravi use?", "team.pdf", 4, ["Rust"]),
    ("Who runs the Willow warehouse?", "operations.pdf", 1, ["Kavya Sen"]),
    ("Where is the Birch warehouse located?", "operations.pdf", 2, ["Jaipur"]),
    ("By what percentage did Coral cut stockouts?", "operations.pdf", 3, ["12"]),
    ("Which day is the library closed?", "library.txt", 1, ["Friday"]),
    ("What is Mira Rao's favorite sport?", None, None, []),
    ("What is the street address of the Birch warehouse?", None, None, []),
    ("How much did the engineering retreat cost?", None, None, []),
    ("Who manages the Birch warehouse?", "operations.pdf", 2, ["Adil Khan"]),
    ("Where do engineers go for their annual retreat?", "travel.txt", 1, ["Mysuru"]),
    ("How many employees work at Juniper Field Labs?", None, None, []),
]


def pdf(pages):
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=600, height=400)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    target = BytesIO()
    writer.write(target)
    return target.getvalue()


def evaluate(retrieval_only=False):
    rows = []
    with TemporaryDirectory() as tmp, patch.object(documents, "DATABASE", Path(tmp) / "demo.db"):
        for name, pages in FILES.items():
            data = pdf(pages) if name.endswith(".pdf") else pages[0].encode()
            info = documents.upload(UploadFile(BytesIO(data), filename=name))
            if info["chunk_count"] != len(pages):
                raise RuntimeError(f"Indexing failed for {name}")
        for query, name, page, terms in CASES:
            req = answers.Question(query=query)
            start = perf_counter()
            hits = search(req)
            elapsed = perf_counter() - start
            pages = [(h["name"], h["page"]) for h in hits]
            expected = (name, page)
            rank = pages.index(expected) + 1 if expected in pages else None
            row = dict(query=query, expected=name, page=page, rank=rank, terms=terms,
                       search_ms=round(elapsed * 1000, 2))
            if not retrieval_only:
                start = perf_counter()
                result = answers.ask(req)
                text = result["answer"]
                sources = [(h["name"], h["page"]) for h in result["sources"]]
                row.update(seconds=round(perf_counter() - start, 2), answer=text,
                           citations=sources, abstained=text == answers.MISSING,
                           matched=bool(terms) and all(re.search(r"\b" + re.escape(t) +
                               (r"s?\b" if t == "Friday" else r"\b"), text, re.I) for t in terms),
                           correct_page=sources == [expected])
            rows.append(row)
            print(row, flush=True)
    return rows


def summary(rows):
    known = [r for r in rows if r["expected"]]
    unknown = [r for r in rows if not r["expected"]]
    metrics = dict(answerable=len(known), missing=len(unknown),
                   top1=sum(r["rank"] == 1 for r in known),
                   top4=sum(bool(r["rank"]) for r in known),
                   median_search_ms=round(median(r["search_ms"] for r in rows), 2))
    if "answer" in rows[0]:
        metrics.update(term_matches=sum(r["matched"] for r in known),
                       correct_page=sum(r["correct_page"] for r in known),
                       grounded_matches=sum(r["matched"] and r["correct_page"] for r in known),
                       abstentions=sum(r["abstained"] for r in unknown),
                       median_seconds=median(r["seconds"] for r in rows))
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retrieval-only", action="store_true")
    args = parser.parse_args()
    rows = evaluate(args.retrieval_only)
    report = dict(model=None if args.retrieval_only else answers.MODEL,
                  encoder=embeddings.MODEL, metrics=summary(rows), cases=rows)
    print(report["metrics"])
    output = "retrieval.json" if args.retrieval_only else "results.json"
    Path(__file__).with_name(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
