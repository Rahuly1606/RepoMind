"""Bounded CPU-only cross-encoder scoring. Inputs are always local."""

import logging
import os
from functools import lru_cache
from pathlib import Path
import threading
import numpy as np
from telemetry import span

DIR = os.getenv("RERANKER_DIR", "")
MODEL = "ms-marco-MiniLM-L-2-v2@1b5cd67b:quint8"
LOCK = threading.BoundedSemaphore(1)
LOG = logging.getLogger("rerank")


@lru_cache(maxsize=1)
def load(folder):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
    tok.enable_truncation(max_length=256)
    tok.enable_padding()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(Path(folder) / "model_quint8_avx2.onnx"),
        opts,
        providers=["CPUExecutionProvider"],
    )
    return tok, model


def scores(query, items):
    tok, model = load(DIR)
    encoded = tok.encode_batch(
        [(query[:500], c["path"] + "\n" + c["text"][:1800]) for c in items]
    )
    fields = {
        "input_ids": "ids",
        "attention_mask": "attention_mask",
        "token_type_ids": "type_ids",
    }
    feed = {
        i.name: np.asarray(
            [getattr(e, fields[i.name]) for e in encoded], dtype=np.int64
        )
        for i in model.get_inputs()
    }
    values = model.run(None, feed)[0].reshape(-1)
    if len(values) != len(items) or not np.all(np.isfinite(values)):
        raise ValueError("invalid model output")
    return values


def order(query, items, exact):
    if not DIR or len(items) < 2 or not LOCK.acquire(timeout=1):
        return items
    try:
        with span("rerank.cross_encoder"):
            values = scores(query, items)
            ranks = np.argsort(-values, kind="stable").argsort()
            # Keep exact matches ahead of topical results. Blend ranks, not logits.
            indices = sorted(
                range(len(items)),
                key=lambda i: (items[i]["id"] not in exact, i + 1.5 * ranks[i]),
            )
            return [items[i] for i in indices]
    except Exception as exc:
        LOG.warning("cross-encoder fallback %s", type(exc).__name__)
        return items
    finally:
        LOCK.release()
