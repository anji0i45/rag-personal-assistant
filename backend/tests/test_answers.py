import httpx
import pytest
from fastapi import HTTPException

from app import answers


def test_citation_mapping(monkeypatch):
    hits = [{"passage": "Not here"}, {"passage": "Mira writes\nPython.", "page": 4}]
    question = answers.Question(query="What language?")
    monkeypatch.setattr(answers, "search", lambda _: hits)
    draft = answers.Draft(answer="Python.", quotes=["Mira writes Python."])
    monkeypatch.setattr(answers, "generate", lambda *_: draft)
    assert answers.ask(question) == {"answer": "Python.", "sources": hits[1:]}
    for quotes in [[], [""], ["Mira writes Rust."], ["Python", "Rust"]]:
        draft.quotes = quotes
        assert answers.ask(question)["sources"] == []


def test_empty_library(monkeypatch):
    monkeypatch.setattr(answers, "search", lambda _: [])
    monkeypatch.setattr(answers, "generate", lambda *_: pytest.fail("Unexpected LLM call"))
    assert answers.ask(answers.Question(query="Hello"))["answer"] == answers.MISSING


def test_offline(monkeypatch):
    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.Client, "post", unavailable)
    with pytest.raises(HTTPException) as error:
        answers.generate("Hello", ["test"])
    assert error.value.status_code == 503
