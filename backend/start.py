"""Provision local weights once per volume, then start the API."""
import hashlib
import os
import time
import subprocess

import httpx

from app.rerank import provision as provision_reranker
from app.answers import MODEL, OLLAMA_URL
from download_model import ROOT, download

HASHES = {
    "model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def valid():
    for name, checksum in HASHES.items():
        path = ROOT / name
        if not path.is_file():
            return False
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != checksum:
                return False
    return True


def provision():
    if not valid():
        print("Downloading MiniLM tokenizer and weights")
        download()
        if not valid():
            raise RuntimeError("MiniLM checksum mismatch")
    try:
        provision_reranker()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError):
        print("Reranker unavailable. Hybrid search remains available.")
    with httpx.Client(base_url=OLLAMA_URL, timeout=3600, trust_env=False) as client:
        for attempt in range(3):
            try:
                models = client.get("/api/tags").raise_for_status().json()["models"]
                if any(m["name"] == MODEL for m in models):
                    return
                print("Downloading", MODEL)
                result = client.post("/api/pull", json={"model": MODEL, "stream": False})
                if result.raise_for_status().json().get("status") == "success":
                    return
            except httpx.HTTPError:
                if attempt == 2:
                    raise
            time.sleep(5)
        raise RuntimeError("Ollama model download did not complete")


if __name__ == "__main__":
    provision()
    os.execlp("uvicorn", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log")
