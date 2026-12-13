from app import documents
from evaluate import evaluate, summary


def test_isolated_retrieval(monkeypatch, tmp_path):
    private = tmp_path / "private.db"
    monkeypatch.setattr(documents, "DATABASE", private)
    rows = evaluate(retrieval_only=True)
    assert documents.DATABASE == private and not private.exists()
    assert summary(rows)["top4"] == 10
    assert all("answer" not in row for row in rows)


def test_wrong_page_does_not_count_as_grounded():
    common = dict(search_ms=1, seconds=2, answer="test", matched=True, correct_page=False)
    result = summary([
        dict(common, expected="test.pdf", rank=3, abstained=False),
        dict(common, expected=None, rank=None, abstained=True),
    ])
    assert result["top1"] == 0 and result["top4"] == 1
    assert result["term_matches"] == 1 and result["grounded_matches"] == 0
    assert result["abstentions"] == 1
