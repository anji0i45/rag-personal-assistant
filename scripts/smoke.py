"""For an isolated CI stack only. Verify startup, upload, generation and persistence."""
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = "http://127.0.0.1:8080"


def call(path, data=None, kind="application/json"):
    req = Request(ROOT + "/api/" + path, data=data, headers={"Content-Type": kind})
    with urlopen(req, timeout=210) as response:
        return json.load(response)


assert b"Petal" in urlopen(ROOT).read()
assert call("status")["ollama_model"] == "installed"
if len(sys.argv) == 1:
    assert not call("documents") and not call("chats"), "Run only on a fresh test stack"
    sample = (Path(__file__).resolve().parents[1] / "sample.txt").read_bytes()
    raw = (b'--petal-test\r\nContent-Disposition: form-data; name="file"; filename="sample.txt"'
           b'\r\nContent-Type: text/plain\r\n\r\n' + sample + b'\r\n--petal-test--\r\n')
    assert call("documents", raw, "multipart/form-data; boundary=petal-test")["chunk_count"]
    call("chats", b'{"query":"What technical skills does Mira have?"}')
assert call("documents")[0]["chunk_count"]
turn = call("chats/" + call("chats")[0]["id"])["turns"][0]
assert "Python" in turn["answer"] and turn["sources"][0]["name"] == "sample.txt", turn
if "--connected" in sys.argv:
    assert {s["provider"] for s in call("connect")} == {"drive", "slack", "notion"}
    for method in ("hybrid", "reranked"):
        hits = call("search", json.dumps({"query": "Mira", "retrieval": method}).encode())
        assert hits and hits[0]["provider"] == "upload"
        if method == "reranked":
            assert "relevance" in hits[0]
print("Verified web, API, indexed file, saved chat and citation")
