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


def test_salary_estimate_and_market_followup(monkeypatch):
    monkeypatch.setattr(answers, "search", lambda _: [{"passage": "Five years in analytics."}])
    monkeypatch.setattr(answers, "model_output", lambda *_: pytest.fail("No pay evidence"))
    q = answers.Question(query="What annual CTC could this person earn in 2027?")
    result = answers.ask(q)
    assert "salary" in result["answer"] and not result["sources"]
    history = [{"question": q.query, "answer": result["answer"]}]
    followup = answers.Question(query="Assume according to the market")
    assert answers.finish(answers.response_events(followup, history, True)) == result


def test_salary_with_evidence(monkeypatch):
    hit = {"passage": "The annual CTC is INR 900,000."}
    monkeypatch.setattr(answers, "search", lambda _: [hit])
    monkeypatch.setattr(answers, "generate", lambda *_: answers.Draft(
        answer="INR 900,000", quotes=[hit["passage"]]))
    assert answers.ask(answers.Question(query="What is the salary?"))["sources"] == [hit]


def test_auto_guidance_and_strict_mode(monkeypatch):
    hit = {"passage": "Experience with Python and SQL."}
    monkeypatch.setattr(answers, "search", lambda _: [hit])

    def model(*args, **kwargs):
        assert kwargs["skills"] and args[1] == [hit["passage"]]
        yield from ()
        return answers.SkillPlan(suggestions=[
            answers.Recommendation(existing_skill="Python", next_skill="Profiling", practice_project="Measure latency."),
            answers.Recommendation(existing_skill="Java", next_skill="SQL", practice_project="Tune queries."),
        ])

    monkeypatch.setattr(answers, "model_output", model)
    q = answers.Question(query="What skill is missing in my resume?", mode="auto")
    result = answers.finish(answers.response_events(q, [], True))
    assert "Build on Python with Profiling" in result["answer"]
    assert "Already mentioned: SQL" in result["answer"]
    assert "Java" not in result["answer"]
    assert result["sources"] == [hit]
    monkeypatch.setattr(answers, "generate", lambda *_: answers.Draft(answer="", quotes=[]))
    assert answers.ask(q.model_copy(update={"mode": "files"}))["answer"] == answers.MISSING


def test_general_knowledge_without_files(monkeypatch):
    monkeypatch.setattr(answers, "search", lambda _: [])

    def model(*args, **kwargs):
        assert kwargs["advice"]
        yield from ()
        return "General explanation"

    monkeypatch.setattr(answers, "model_output", model)
    q = answers.Question(query="Explain gradient descent", mode="ai")
    assert answers.ask(q) == {"answer": answers.GUIDANCE + "\n\nGeneral explanation", "sources": []}
    assert answers.ask(q.model_copy(update={"document_id": "a"*64}))["answer"] == answers.MISSING


def test_skill_plan_tries_adjacent_skills(monkeypatch):
    def model(question, *args, **kwargs):
        yield from ()
        skills = ["Testing", "Profiling"] if "already uses" in question else ["Python", "SQL"]
        return answers.SkillPlan(suggestions=[
            answers.Recommendation(existing_skill="Python", next_skill=s, practice_project="Try it.")
            for s in skills
        ])

    monkeypatch.setattr(answers, "model_output", model)
    result = answers.skill_plan("What skills are missing?", ["Python and SQL"], [])
    assert "Testing" in result and "Profiling" in result and "Already mentioned" not in result
