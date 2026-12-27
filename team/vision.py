"""Finds people in a robot's camera picture with YOLO pose. No faces are recognised and nothing is stored."""
import cv2
import numpy as np
import onnxruntime as ort

from common.site import ROOT


def clothes(img, box):
    """Colours of someone's clothes as a short list of numbers. No face, and it is forgotten after the trip."""
    x, y, w, h = box
    a = img[int(max(y + .22 * h, 0)):int(max(y + .85 * h, 0)), int(max(x + .3 * w, 0)):int(max(x + .7 * w, 0))]
    if a.size < 60:
        return None
    H = cv2.calcHist([cv2.cvtColor(a, cv2.COLOR_RGB2HSV)], [0, 1, 2], None, [12, 3, 3], [0, 180, 0, 256, 0, 256]).ravel()
    return np.sqrt(H / H.sum())


def alike(a, b):
    """0 = other clothes, 1 = the same."""
    return 1.0 if a is None or b is None else float(a @ b)


class Vision:
    def __init__(self, threads=4):
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        o.log_severity_level = 3
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")     # do not keep the processor busy while waiting
        self.net = ort.InferenceSession(str(ROOT / "models/yolo26s-pose.onnx"), o, providers=["CPUExecutionProvider"])

    def detect(self, img, conf=.40):
        """img: 640 x 360 RGB. Returns a list of dict(box, score, hand, bearing, height_deg)."""
        x = np.full((384, 640, 3), 114, np.uint8)
        x[12:372] = img
        y = self.net.run(None, {"images": (x.transpose(2, 0, 1)[None] / 255).astype(np.float32)})[0][0].T
        y = y[y[:, 4] > conf]
        out = []
        y = y[np.argsort(-y[:, 4])]
        while len(y):
            b, y = y[0], y[1:]
            cx, cy, w, h = b[:4]
            if len(y):                                            # drop other boxes around the same person
                ix = np.minimum(cx + w / 2, y[:, 0] + y[:, 2] / 2) - np.maximum(cx - w / 2, y[:, 0] - y[:, 2] / 2)
                iy = np.minimum(cy + h / 2, y[:, 1] + y[:, 3] / 2) - np.maximum(cy - h / 2, y[:, 1] - y[:, 3] / 2)
                inter = np.clip(ix, 0, None) * np.clip(iy, 0, None)
                y = y[inter / (w * h + y[:, 2] * y[:, 3] - inter) < .5]
            k = b[5:].reshape(17, 3)
            # raised hand: the wrist is above the shoulder and the forearm points up (joints: 5-6 shoulders, 7-8 elbows, 9-10 wrists)
            hand = any(k[j][2] > .5 and k[j][1] < min(k[j - 4][1] - .05 * h, k[j - 2][1] - .08 * h) for j in (9, 10))
            out.append(dict(box=[float(v) for v in (cx - w / 2, cy - h / 2 - 12, w, h)], score=float(b[4]), hand=bool(hand), look=clothes(img, (cx - w / 2, cy - h / 2 - 12, w, h)),
                            bearing=float(np.radians((320 - cx) * .25)), height_deg=float(h * .25)))
        return out

    @staticmethod
    def locate(robot, found):
        """Direction from the camera, distance from the LiDAR. Without LiDAR points, guess from the height."""
        s = robot.strangers()
        s = robot.to_robot(s) if len(s) else s
        for f in found:
            b, r = f["bearing"], None
            if len(s):
                a = np.arctan2(s[:, 1], s[:, 0])
                k = np.abs((a - b + np.pi) % (2 * np.pi) - np.pi) < .07
                if k.sum() >= 2:
                    r = float(np.median(np.sort(np.hypot(*s[k].T))[:6])) + .05
            if r is None:
                r = min(1.6 / max(np.tan(np.radians(f["height_deg"])), .08), 12)
            a = robot.p[2] + b
            f["xy"] = [float(robot.p[0] + r * np.cos(a)), float(robot.p[1] + r * np.sin(a))]
        robot.seen, robot.seen_t = found, robot.t
        return found
