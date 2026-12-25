import hashlib
import io
import json
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from pypdf import PdfReader

from . import postgres
from .formats import MAX_TEXT, SUPPORTED, TEXT, csv_text, extra_pages, scan_pdf
from .embeddings import INDEX_LOCK, MODEL, embed

router = APIRouter(prefix="/api/documents")
DATA_DIR = Path(__file__).resolve().parents[2] / "data/uploads"
MAX_BYTES = 10 * 1024 * 1024


def snapshot(db):
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")


@contextmanager
def database():
    with postgres.connect(postgres.dsn()) as connection:
        from .workspaces import select
        select(connection)
        if connection.info.transaction_status:
            connection.commit()
        yield postgres.Postgres(connection)


def extract(name: str, raw: bytes) -> list[str]:
    if not raw:
        raise HTTPException(400, "This file is empty.")
    suffix = Path(name).suffix.lower()
    if suffix in TEXT:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(400, "Save your text file as UTF-8.") from None
        if len(text) > MAX_TEXT:
            raise HTTPException(413, "Split the file into parts of at most 500,000 characters.")
        if text.startswith("%PDF-") or any(ord(c) < 32 and c not in "\r\n\t\f" for c in text):
            raise HTTPException(400, "Expected a plain text file.")
        pages = [csv_text(text) if suffix == ".csv" else text.strip()]
    elif suffix == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(400, "Invalid PDF header.")
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise HTTPException(400, "Upload an unlocked PDF.")
            if len(reader.pages) > 300:
                raise HTTPException(413, "PDFs are limited to 300 pages.")
            pages = []
            total = 0
            for page in reader.pages:
                content = (page.extract_text() or "").strip()
                total += len(content)
                if total > MAX_TEXT:
                    raise HTTPException(413, "Split the PDF into parts of at most 500,000 characters.")
                pages.append(content)
            if not all(pages):
                scan_pdf(raw, pages)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, "Could not read this PDF.") from None
    elif suffix in SUPPORTED:
        pages = extra_pages(raw, suffix)
    else:
        raise HTTPException(415, "Unsupported file type. Choose a supported document or image.")
    if sum(map(len, pages)) > MAX_TEXT:
        raise HTTPException(413, "Split the extracted text into smaller files.")
    if not any(pages):
        raise HTTPException(422, "No readable text found. Try a clearer scan or a text document.")
    return pages


@router.post("", status_code=201)
def upload(file: UploadFile, background: bool = False):
    name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if len(name) > 200 or any(unicodedata.category(c) in {"Cc", "Cf"} for c in name):
        raise HTTPException(400, "Use a shorter filename without control characters.")
    if Path(name).suffix.lower() not in SUPPORTED:
        raise HTTPException(415, "Unsupported file type. Choose a supported document or image.")
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File exceeds 10 MiB.")
    digest = hashlib.sha256(raw).hexdigest()
    with database() as db:
        if db.execute("SELECT 1 FROM documents WHERE id=?", (digest,)).fetchone():
            raise HTTPException(409, "This document is already in your library.")
    if not raw:
        raise HTTPException(400, "This file is empty.")
    pages = [] if background else extract(name, raw)
    info = dict(id=digest, provider="upload", name=name, size=len(raw), page_count=len(pages))
    with database() as db:
        result = db.execute(
            """INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO NOTHING""",
            (digest, name, len(raw), len(pages), json.dumps(pages), raw),
        )
        if not result.rowcount:
            raise HTTPException(409, "This document is already in your library.")
        db.execute("""INSERT INTO source_items(provider, account, external_id, document_id)
                      VALUES ('upload', '', ?, ?)""", (digest, digest))
        if background:
            db.execute("INSERT INTO index_jobs(document_id) VALUES (?)", (digest,))
            return dict(info, chunk_count=0, state="queued", attempts=0)
    info["chunk_count"] = 0
    try:
        info["chunk_count"] = build_index(digest)
    except HTTPException as error:
        if error.status_code != 503:
            raise
        # Preserve a successful upload even if the local model is unavailable.
    return info


def build_index(doc_id):
    with INDEX_LOCK:
        with database() as db:
            row = db.execute("SELECT pages FROM documents WHERE id=?", (doc_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Document not found.")
            count = db.execute("SELECT COUNT(*) FROM chunks WHERE document_id=? AND model=?",
                               (doc_id, MODEL)).fetchone()[0]
            if count:
                return count
        try:
            chunks = list(embed(json.loads(row["pages"])))
        except Exception as error:
            raise HTTPException(503, "Indexing failed. Check the local MiniLM files and retry.") from error
        if not chunks:
            raise HTTPException(503, "No tokens found in the extracted text.")
        with database() as db:
            if not db.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone():
                raise HTTPException(404, "Document deleted during indexing.")
            db.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
            db.insert_chunks((
                (doc_id, i, page, text, vector, MODEL)
                for i, (page, text, vector) in enumerate(chunks)
            ))
        return len(chunks)


@router.post("/{doc_id}/index")
def index_document(doc_id: str, background: bool = False):
    with database() as db:
        if not db.execute("SELECT id FROM documents WHERE id=? FOR UPDATE", (doc_id,)).fetchone():
            raise HTTPException(404, "Document not found.")
        job = db.execute("SELECT state FROM index_jobs WHERE document_id=? FOR UPDATE", (doc_id,)).fetchone()
        if job and job[0] != "failed":
            raise HTTPException(409, "Already indexing this file.")
        if background or job:
            db.execute("DELETE FROM index_jobs WHERE document_id=?", (doc_id,))
            db.execute("INSERT INTO index_jobs(document_id) VALUES (?)", (doc_id,))
            return dict(chunk_count=0, state="queued", attempts=0, error=None)
    return {"chunk_count": build_index(doc_id)}


@router.get("")
def documents():
    with database() as db:
        return [{key: value for key, value in row.items()
                 if value is not None or key not in ("state", "attempts", "error")}
                for row in db.execute(
            """SELECT id, name, size, page_count, j.state, j.attempts, j.error,
                      (SELECT provider FROM source_items WHERE document_id=documents.id LIMIT 1) AS provider,
                      (SELECT COUNT(*) FROM chunks WHERE document_id=documents.id AND model=?) AS chunk_count
               FROM documents LEFT JOIN index_jobs j ON j.document_id=documents.id ORDER BY documents.rowid DESC""", (MODEL,)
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
