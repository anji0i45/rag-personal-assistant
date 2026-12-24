import hashlib
import io
import json
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from pypdf import PdfReader

from .migrations import migrate
from .formats import MAX_TEXT, SUPPORTED, TEXT, csv_text, extra_pages, scan_pdf
from .embeddings import INDEX_LOCK, MODEL, embed

router = APIRouter(prefix="/api/documents")
DATABASE = Path(__file__).resolve().parents[2] / "data/uploads/documents.sqlite3"
MAX_BYTES = 10 * 1024 * 1024
POSTGRES_DSN = None


def insert_chunks(db, chunks):
    if isinstance(db, sqlite3.Connection):
        db.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)", chunks)
    else:
        db.insert_chunks(chunks)


def snapshot(db):
    if isinstance(db, sqlite3.Connection):
        db.execute("BEGIN")
    else:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")


@contextmanager
def database():
    if POSTGRES_DSN:
        from .postgres import Postgres, connect
        with connect(POSTGRES_DSN) as connection:
            yield Postgres(connection)
        return
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, name TEXT, size INTEGER,
            page_count INTEGER, pages TEXT, original BLOB
        )""")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("""CREATE TABLE IF NOT EXISTS chunks (
            document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
            position INTEGER, page INTEGER, passage TEXT,
            embedding BLOB NOT NULL CHECK(length(embedding) = 1536), model TEXT,
            PRIMARY KEY(document_id, position)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS chats (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, latest INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS turns (
            id INTEGER PRIMARY KEY, chat_id TEXT REFERENCES chats(id) ON DELETE CASCADE,
            question TEXT NOT NULL, answer TEXT NOT NULL, scope TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS citations (
            turn_id INTEGER REFERENCES turns(id) ON DELETE CASCADE,
            document_id TEXT, position INTEGER,
            FOREIGN KEY(document_id, position) REFERENCES chunks(document_id, position)
            ON DELETE SET NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat_id, id)")
        db.execute("CREATE INDEX IF NOT EXISTS refs_by_turn ON citations(turn_id)")
        db.execute("CREATE INDEX IF NOT EXISTS refs_by_chunk ON citations(document_id, position)")
        migrate(db)
        yield db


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
def upload(file: UploadFile):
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
    pages = extract(name, raw)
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
            insert_chunks(db, (
                (doc_id, i, page, text, vector, MODEL)
                for i, (page, text, vector) in enumerate(chunks)
            ))
        return len(chunks)


@router.post("/{doc_id}/index")
def index_document(doc_id: str):
    return {"chunk_count": build_index(doc_id)}


@router.get("")
def documents():
    with database() as db:
        return [dict(row) for row in db.execute(
            """SELECT id, name, size, page_count,
                      (SELECT provider FROM source_items WHERE document_id=documents.id LIMIT 1) AS provider,
                      (SELECT COUNT(*) FROM chunks WHERE document_id=documents.id AND model=?) AS chunk_count
               FROM documents ORDER BY rowid DESC""", (MODEL,)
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
