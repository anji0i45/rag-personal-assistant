"""Optional CPU cross-encoder, shared by search and routed chat."""
import hashlib
import subprocess
from functools import lru_cache
from threading import Lock

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from download_model import ROOT

DIRECTORY = ROOT.parent / "reranker"
BASE = "https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2/resolve/a09144355adeed5f58c8ed011d209bf8ee5a1fec/"
FILES = {
    "onnx/model_quantized.onnx": "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}
LOCK = Lock()


def valid(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == expected


def provision():
    DIRECTORY.mkdir(exist_ok=True, parents=True)
    for remote, checksum in FILES.items():
        path = DIRECTORY / remote.split("/")[-1]
        if not valid(path, checksum):
            tmp = path.with_suffix(".part")
            subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "180",
                            "-o", str(tmp), BASE + remote], check=True)
            if not valid(tmp, checksum):
                raise ValueError("Reranker checksum mismatch")
            tmp.replace(path)


@lru_cache(maxsize=1)
def load():
    for remote, checksum in FILES.items():
        if not valid(DIRECTORY / remote.split("/")[-1], checksum):
            raise ValueError("Run python -m app.rerank to install verified weights.")
    tokenizer = Tokenizer.from_file(str(DIRECTORY / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(DIRECTORY / "model_quantized.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


def rerank(question, hits):
    if not hits:
        return []
    with LOCK:
        tokenizer, session = load()
        pairs = tokenizer.encode_batch([(question, h["passage"]) for h in hits])
        fields = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
        inputs = {key.name: np.array([getattr(pair, fields[key.name]) for pair in pairs], dtype=np.int64)
                  for key in session.get_inputs()}
        scores = session.run(None, inputs)[0].reshape(-1)
    return [dict(hits[i], relevance=float(scores[i])) for i in np.argsort(-scores, kind="stable")]


if __name__ == "__main__":
    provision()
