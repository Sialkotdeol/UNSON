"""Compares sentences by meaning with a small language model (multilingual E5), on this laptop. English, Hindi and Punjabi."""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent / "model"


class Meaning:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        o = ort.SessionOptions()
        o.intra_op_num_threads = 2
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = ort.InferenceSession(str(HERE / "e5.onnx"), o, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(HERE / "tokenizer.json")).compile()

    def __call__(self, text):
        ids = np.array([self.tok.encode("query: " + text).ids[:128]], np.int64)
        h = self.net.run(None, dict(input_ids=ids, attention_mask=np.ones_like(ids), token_type_ids=np.zeros_like(ids)))[0][0].mean(0)
        return h / np.linalg.norm(h)


def load():
    """None when the model is not installed: then the simple matching is used."""
    return Meaning() if (HERE / "e5.onnx").is_file() else None
