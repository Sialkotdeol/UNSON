"""Finds things by name in a camera picture (Grounding DINO). It takes about 2 seconds, so it searches; it never steers."""
import cv2
import numpy as np

from common.site import ROOT

FILES = [ROOT / "models/ai/dino.onnx", ROOT / "models/ai/dino_tokenizer.json"]
SURE = .42                                       # measured: suitcases score .42 to .92, an empty hall up to .30
OTHERS = ["desk", "wall", "box", "person", "table", "column", "plant", "trash bin", "bench", "door", "window"]      # what it could be instead
HUE = {"red": 0, "orange": 14, "yellow": 28, "green": 60, "blue": 110, "purple": 145}                                # OpenCV: 0 to 180
SURE_MARK = .38                                  # for landmark(): things that are there score mostly .41 to .85, others up to .40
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
        return self.answer(box, p.max(1))

    def landmark(self, img, thing):
        """Like find, but the thing must win against other likely names, and have the colour that was asked for."""
        words = thing.split()
        names = [thing] + [o for o in OTHERS if not set(o.split()) & set(words)]
        p, box, _ = self.scores(img, " ".join(n + "." for n in names))
        each, col = [], 1
        for n in names:
            k = len(self.tok.encode(n).ids) - 2
            each.append(p[:, col:col + k].max(1))
            col += k + 1
        s = np.where(each[0] >= np.max(each[1:], 0), each[0], 0)
        hue = next((HUE[w] for w in words if w in HUE), None)
        if hue:
            hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
            right = (np.abs((hsv[..., 0].astype(int) - hue + 90) % 180 - 90) < 14) & (hsv[..., 1] > 70) & (hsv[..., 2] > 40)
            for i in np.flatnonzero(s > .25):
                x, y, w, h = box[i]
                part = right[int(max(y - h / 2, 0)):int(y + h / 2) + 1, int(max(x - w / 2, 0)):int(x + w / 2) + 1]
                s[i] *= part.size > 0 and part.mean() > .2
        return self.answer(box, s)

    def answer(self, box, s):
        s = np.where(box[:, 1] - box[:, 3] / 2 > 290, 0, s)          # the empty edge at the bottom of the wide lens is not a thing
        i = int(s.argmax())
        x, y, w, h = map(float, box[i])
        down = np.radians(max((y + h / 2 - 180) * .25, 2))      # it stands on the floor: how far down is its lower edge?
        return dict(score=float(s[i]), bearing=float(np.radians((320 - x) * .25)), distance=float(np.clip(.30 / np.tan(down), .4, 8)), box=[x - w / 2, y - h / 2, w, h])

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
