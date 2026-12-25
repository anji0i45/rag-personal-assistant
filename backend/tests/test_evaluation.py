from app import documents
from evaluate import evaluate, summary


def test_isolated_retrieval(monkeypatch, tmp_path):

    rows = evaluate(retrieval_only=True)
    with documents.database() as db:
        assert not db.execute("SELECT 1 FROM documents").fetchone()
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
