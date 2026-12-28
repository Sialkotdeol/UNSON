"""Text to speech on this laptop (Kokoro). Every robot has its own voice, see voices in config/team.yaml."""
import io
import threading
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent / "model/voice"


class Mouth:
    def __init__(self):
        import onnxruntime as ort
        from kokoro_onnx import Kokoro
        o = ort.SessionOptions()
        o.intra_op_num_threads = 5
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = Kokoro.from_session(ort.InferenceSession(str(HERE / "kokoro.onnx"), o, providers=["CPUExecutionProvider"]), str(HERE / "voices.bin"))
        self.lock, self.wav = threading.Lock(), lru_cache(200)(self._wav)      # sentences that come again are ready at once

    def _wav(self, text, voice):
        if voice not in self.net.get_voices():
            voice = "af_heart"
        with self.lock:
            x, rate = self.net.create(text, voice=voice, lang="en-gb" if voice[0] == "b" else "en-us")
        x = x * min(.12 / (np.sqrt(np.mean(x ** 2)) + 1e-6), .95 / (abs(x).max() + 1e-6))      # all voices equally loud
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams((1, 2, rate, 0, "NONE", ""))
            w.writeframes((x * 32767).astype("<i2").tobytes())
        return out.getvalue()


def load():
    """None when the voice is not installed."""
    return Mouth() if (HERE / "kokoro.onnx").is_file() else None
