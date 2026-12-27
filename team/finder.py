"""Finds things by name in a camera picture (Grounding DINO). It takes about 2 seconds, so it searches; it never steers."""
import cv2
import numpy as np

from common.site import ROOT

FILES = [ROOT / "models/ai/dino.onnx", ROOT / "models/ai/dino_tokenizer.json"]
SURE = .42                                       # measured: suitcases score .42 to .92, an empty hall up to .30
THINGS = ["suitcase", "backpack", "cardboard box", "chair", "bottle", "umbrella"]
MEAN, STD = np.array([.485, .456, .406]) * 255, np.array([.229, .224, .225]) * 255


class Finder:
    def __init__(self, threads=5):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        o.enable_cpu_mem_arena = False                  # give the memory back after each picture: 0.5 GB instead of 3 GB
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = ort.InferenceSession(str(FILES[0]), o, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(FILES[1])).compile()

    def scores(self, img, text):
        """For 900 boxes: how well each word piece fits, and the box (x, y, w, h in pixels, x and y in the middle)."""
        h, w = img.shape[:2]
        k = 800 / max(h, w)
        small = cv2.resize(img, (int(w * k), int(h * k)))
        x, mask = np.zeros((800, 800, 3), np.float32), np.zeros((1, 800, 800), np.int64)
        x[:small.shape[0], :small.shape[1]] = (small - MEAN) / STD
        mask[0, :small.shape[0], :small.shape[1]] = 1
        ids = np.array([self.tok.encode(text).ids], np.int64)
        logit, box = self.net.run(None, dict(pixel_values=x.transpose(2, 0, 1)[None], input_ids=ids, token_type_ids=ids * 0, attention_mask=ids * 0 + 1, pixel_mask=mask))
        return 1 / (1 + np.exp(-logit[0][:, :ids.shape[1]])), box[0] * [w, h, w, h], ids[0]

    def find(self, img, thing):
        """Best match for one thing: dict(score, bearing, distance, box)."""
        p, box, _ = self.scores(img, f"a {thing}.")
        i = int(p.max(1).argmax())
        x, y, w, h = map(float, box[i])
        down = np.radians(max((y + h / 2 - 180) * .25, 2))      # it stands on the floor: how far down is its lower edge?
        return dict(score=float(p[i].max()), bearing=float(np.radians((320 - x) * .25)), distance=float(np.clip(.30 / np.tan(down), .4, 8)), box=[x - w / 2, y - h / 2, w, h])

    def name(self, img, bearing):
        """What is the thing in this direction? Returns a word, or None when it is not clear."""
        x = int(np.clip(320 - np.degrees(bearing) / .25, 120, 520))
        p, box, ids = self.scores(img[60:300, x - 120:x + 120], " ".join(t + "." for t in THINGS))
        best, col = {}, 1
        for t in THINGS:                                         # add up which word pieces belong to which thing
            n = len(self.tok.encode(t).ids) - 2
            best[t] = float(p[:, col:col + n].max())
            col += n + 1
        t = max(best, key=best.get)
        return t if best[t] > .28 else None


def load():
    return Finder() if all(f.is_file() for f in FILES) else None
