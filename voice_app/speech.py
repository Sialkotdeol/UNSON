"""Speech to text and text to speech on this laptop, port 8001. It runs in its own Python (.venv-speech). Nothing is recorded or stored.

POST /hear with raw 16 kHz float32 sound. A tiny model (Silero VAD) checks that somebody speaks, then Qwen3-ASR writes it down.
POST /say with {text, voice} gives the spoken words as a WAV sound (mouth.py).
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from qwen_asr import Qwen3ASRModel

from voice_app.mouth import load as load_mouth

ROOT = Path(__file__).resolve().parent.parent
HINT = "UNISON robot. auditorium, washroom, food court, workshop, robotics lab, help desk, keynote, suitcase"


class Ears:
    def __init__(self):
        torch.set_num_threads(6)
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        self.vad = ort.InferenceSession(str(ROOT / "models/ai/vad.onnx"), o, providers=["CPUExecutionProvider"])
        self.asr = Qwen3ASRModel.from_pretrained(str(ROOT / "voice_app/model/speech"), dtype=torch.bfloat16, device_map="cpu", max_new_tokens=96)
        self.lock = threading.Lock()

    def speech(self, x):
        """Cuts away silence. Returns None when nobody speaks."""
        state, last, p = np.zeros((2, 1, 128), np.float32), np.zeros(64, np.float32), []
        for i in range(0, len(x) - 511, 512):
            part = x[i:i + 512]
            y, state = self.vad.run(None, dict(input=np.r_[last, part][None], state=state, sr=np.array(16000, np.int64)))
            last = part[-64:]
            p.append(float(y[0, 0]))
        k = np.flatnonzero(np.array(p) > .5)
        if len(k) < 4:                                       # less than about 0.13 s of speech
            return None
        return x[max(k[0] - 6, 0) * 512:(k[-1] + 8) * 512]

    def text(self, x):
        with self.lock:
            x = self.speech(x[:16000 * 15])
            return "" if x is None else self.asr.transcribe(audio=(x, 16000), language="English", context=HINT)[0].text


class Web(BaseHTTPRequestHandler):
    def do_GET(self):
        self.reply(dict(ok=True))

    def do_POST(self):
        n = min(int(self.headers.get("Content-Length", 0)), 16000 * 4 * 20)
        if self.path == "/say":
            d = json.loads(self.rfile.read(n))
            return self.reply(MOUTH.wav(d["text"][:400], d["voice"])) if MOUTH else self.send_error(503)
        self.reply(dict(text=EARS.text(np.frombuffer(self.rfile.read(n // 4 * 4), np.float32))))

    def reply(self, d):
        b = d if isinstance(d, bytes) else json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass                                                # never write down what people say


if __name__ == "__main__":
    EARS, MOUTH = Ears(), load_mouth()
    ThreadingHTTPServer(("127.0.0.1", 8001), Web).serve_forever()
