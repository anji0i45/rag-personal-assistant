import json
import logging
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from fastapi.responses import StreamingResponse

from .answers import Question, finish, response_events
from .documents import database, snapshot
import sqlite3

router = APIRouter(prefix="/api/chats")


class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=100, pattern=r"\S")


class Message(Question):
    chat_id: str | None = None


def require_chat(db, chat_id):
    chat = db.execute("SELECT * FROM chats WHERE id=?", (chat_id,)).fetchone()
    if not chat:
        raise HTTPException(404, "Chat no longer exists.")
    return dict(chat)


@router.get("")
def chats():
    with database() as db:
        return [dict(row) for row in db.execute("SELECT * FROM chats ORDER BY latest DESC")]


@router.patch("/{chat_id}")
def rename(chat_id: str, body: Rename):
    with database() as db:
        db.execute("UPDATE chats SET title=? WHERE id=?", (body.title.strip(), chat_id))
        return require_chat(db, chat_id)


@router.delete("/{chat_id}", status_code=204)
def remove(chat_id: str):
    with database() as db:
        if not db.execute("DELETE FROM chats WHERE id=?", (chat_id,)).rowcount:
            raise HTTPException(404, "Chat no longer exists.")


@router.get("/{chat_id}")
def history(chat_id: str):
    with database() as db:
        snapshot(db)
        chat = require_chat(db, chat_id)
        turns = {row["id"]: dict(row, sources=[]) for row in db.execute(
            "SELECT * FROM turns WHERE chat_id=? ORDER BY id", (chat_id,)
        )}
        for row in db.execute("""
            SELECT s.turn_id, d.name, c.page, c.passage, meta.provider, meta.original_url
            FROM citations s JOIN turns t ON t.id=s.turn_id
            LEFT JOIN chunks c ON c.document_id=s.document_id AND c.position=s.position
            LEFT JOIN documents d ON d.id=c.document_id
            LEFT JOIN source_items meta ON meta.document_id=s.document_id
            WHERE t.chat_id=? ORDER BY s.rowid""", (chat_id,)):
            turns[row["turn_id"]]["sources"].append(dict(row))
        return dict(chat, turns=list(turns.values()))


@router.post("")
def send(body: Message):
    return finish(chat_events(body, False))


@router.post("/stream")
def stream_chat(body: Message):
    def lines():
        try:
            yield from (json.dumps(item) + "\n" for item in chat_events(body, True))
        except HTTPException as exc:
            logging.getLogger("uvicorn.error").warning("Petal chat stream failed. status=%d", exc.status_code)
            yield json.dumps({"error": exc.detail}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"X-Accel-Buffering": "no"})


def chat_events(body, stream):
    chat_id = body.chat_id or uuid4().hex
    context = []
    previous = None
    scope = body.document_id or body.provider
    searched = set()
    if body.chat_id is not None:
        with database() as db:
            previous = require_chat(db, chat_id)["latest"]
            rows = db.execute("""
                SELECT question, answer, scope FROM turns t WHERE chat_id=?
                AND NOT EXISTS (SELECT 1 FROM citations WHERE turn_id=t.id AND document_id IS NULL)
                ORDER BY id DESC LIMIT 3""", (chat_id,))
            for row in rows.fetchall():
                if row["scope"] != scope:
                    break
                context.append({"question": row["question"][:180], "answer": row["answer"][:280]})

    # Release SQLite before inference. Recheck the chat and sources before saving.
    result = yield from response_events(body, list(reversed(context)), stream, searched)
    with database() as db:
        if isinstance(db, sqlite3.Connection):
            db.execute("BEGIN IMMEDIATE")
        elif body.chat_id is not None:
            db.execute("SELECT id FROM chats WHERE id=? FOR UPDATE", (chat_id,))
        if body.chat_id is None:
            db.execute("INSERT INTO chats(id,title) VALUES (?,?)", (chat_id, body.query[:60]))
        elif require_chat(db, chat_id)["latest"] != previous:
            raise HTTPException(409, "The conversation changed. Reopen it and retry.")
        turn = db.execute(
            "INSERT INTO turns(chat_id,question,answer,scope,searched) VALUES (?,?,?,?,?) RETURNING id",
            (chat_id, body.query, result["answer"], scope, ", ".join(sorted(searched))),
        ).fetchone()[0]
        for hit in result["sources"]:
            if not db.execute("SELECT 1 FROM chunks WHERE document_id=? AND position=?",
                              (hit["document_id"], hit["position"])).fetchone():
                raise HTTPException(409, "A source was deleted. Ask again.")
            db.execute("INSERT INTO citations VALUES (?,?,?)",
                       (turn, hit["document_id"], hit["position"]))
        db.execute("UPDATE chats SET latest=? WHERE id=?", (turn, chat_id))
    saved = history(chat_id)
    if stream:
        logging.getLogger("uvicorn.error").info("Petal saved turn=%d citations=%d", turn, len(result["sources"]))
        yield {"chat": saved}
    return saved
