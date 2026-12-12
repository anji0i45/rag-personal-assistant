import hashlib
import io
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from pypdf import PdfReader

router = APIRouter(prefix="/api/documents")
DATABASE = Path(__file__).resolve().parents[2] / "data/uploads/documents.sqlite3"
MAX_BYTES = 10 * 1024 * 1024


@contextmanager
def database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, name TEXT, size INTEGER,
            page_count INTEGER, pages TEXT, original BLOB
        )""")
        yield db


def extract(name: str, raw: bytes) -> list[str]:
    if not raw:
        raise HTTPException(400, "This file is empty.")
    suffix = Path(name).suffix.lower()
    if suffix == ".txt":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(400, "Save your text file as UTF-8.") from None
        if "\x00" in text or raw.startswith(b"%PDF-"):
            raise HTTPException(400, "Expected a plain text file.")
        pages = [text.strip()]
    elif suffix == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(400, "Invalid PDF header.")
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise HTTPException(400, "Upload an unlocked PDF.")
            if len(reader.pages) > 300:
                raise HTTPException(413, "PDFs are limited to 300 pages.")
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, "Could not read this PDF.") from None
    else:
        raise HTTPException(415, "Choose a PDF or TXT file.")
    if not any(pages):
        raise HTTPException(422, "No text found. Scanned PDFs need OCR first.")
    return pages


@router.post("", status_code=201)
def upload(file: UploadFile):
    name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File exceeds 10 MiB.")
    digest = hashlib.sha256(raw).hexdigest()
    pages = extract(name, raw)
    info = dict(id=digest, name=name, size=len(raw), page_count=len(pages))
    with database() as db:
        result = db.execute(
            """INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO NOTHING""",
            (digest, name, len(raw), len(pages), json.dumps(pages), raw),
        )
        if not result.rowcount:
            raise HTTPException(409, "This document is already in your library.")
    return info


@router.get("")
def documents():
    with database() as db:
        return [dict(row) for row in db.execute(
            "SELECT id, name, size, page_count FROM documents ORDER BY rowid DESC"
        )]


@router.get("/{doc_id}")
def preview(doc_id: str):
    with database() as db:
        row = db.execute("SELECT pages FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    return [{"page": i, "text": text}
            for i, text in enumerate(json.loads(row["pages"]), 1)]


@router.delete("/{doc_id}", status_code=204)
def delete(doc_id: str):
    with database() as db:
        if not db.execute("DELETE FROM documents WHERE id=?", (doc_id,)).rowcount:
            raise HTTPException(404, "Document not found.")
