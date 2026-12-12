from functools import lru_cache
from itertools import batched
from threading import Lock

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from download_model import ROOT, REVISION

MODEL = f"all-MiniLM-L6-v2:{REVISION}"
INDEX_LOCK = Lock()


@lru_cache(maxsize=1)
def encoder():
    tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    # Two special tokens leave 200 source tokens per window.
    tokenizer.enable_truncation(max_length=202, stride=20)
    tokenizer.no_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(ROOT / "model.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


def windows(tokenizer, pages):
    for page_number, text in enumerate(pages, 1):
        if not text.strip():
            continue
        first = tokenizer.encode(text)
        for window in (first, *first.overflowing):
            spans = [(a, b) for a, b in window.offsets if b > a]
            if spans:
                yield page_number, text[spans[0][0]:spans[-1][1]], window.ids


def embed(pages):
    tokenizer, session = encoder()
    for batch in batched(windows(tokenizer, pages), 8):
        width = max(len(ids) for _, _, ids in batch)
        tokens = np.zeros((len(batch), width), dtype=np.int64)
        mask = np.zeros_like(tokens)
        for i, (_, _, ids) in enumerate(batch):
            tokens[i, :len(ids)] = ids
            mask[i, :len(ids)] = 1
        hidden = session.run(None, {"input_ids": tokens, "attention_mask": mask,
                                    "token_type_ids": np.zeros_like(tokens)})[0]
        pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.all(np.isfinite(norms) & (norms > 0)):
            raise ValueError("Invalid embedding")
        for (page, passage, _), vector in zip(batch, pooled / norms, strict=True):
            yield page, passage, vector.astype("<f4").tobytes()
