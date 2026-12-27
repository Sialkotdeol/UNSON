"""Backup for a broken low sensor: guesses distance from one camera picture (Depth Anything V2 small, metric indoor)."""
import cv2
import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d

from common.site import NEAR, NEAR_MAX, ROOT
from robot.safety import FRONT

FILE = ROOT / "models/ai/depth.onnx"
N, CAM = 364, (.0385, .30)                                   # picture size of the model; the camera: forward of the wheels, above the floor
MEAN, STD = np.array([.485, .456, .406]) * 255, np.array([.229, .224, .225]) * 255
LOW = (.07, .32)                                             # things between these heights are missed by the LiDAR


class Depth:
    def __init__(self, threads=4):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads
        o.enable_cpu_mem_arena = False
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net = ort.InferenceSession(str(FILE), o, providers=["CPUExecutionProvider"])
        X, Y = np.meshgrid(*[(np.arange(N) - N / 2 + .5) / (N / 2)] * 2)          # a straight 90 degree picture, cut from the fisheye one
        r = np.hypot(X, Y) + 1e-9
        k = np.arctan(r) / r * 640 / np.radians(160)
        self.map = (320 + X * k).astype(np.float32), (180 + Y * k).astype(np.float32)
        self.X, self.Y = X[2::4, 2::4], Y[2::4, 2::4]

    def near(self, img):
        """What the low sensor would say: 31 distances from the bumper, NEAR_MAX = free."""
        x = (cv2.remap(img, *self.map, cv2.INTER_LINEAR) - MEAN) / STD
        return self.ranges(self.net.run(None, {"image": x.transpose(2, 0, 1)[None].astype(np.float32)})[0].squeeze()[2::4, 2::4])

    def ranges(self, d):
        # The model's metres are often wrong, but we know how far the floor is. Most of each picture row is floor: use it as a ruler.
        rows = (self.Y[:, 0] > .2) & (self.Y[:, 0] < .62)                    # lower down is the empty edge of the wide lens
        d, X, Y = d[rows], self.X[rows], self.Y[rows]
        ruler = uniform_filter1d(median_filter(np.percentile(d * Y / CAM[1], 75, axis=1), 9, mode="nearest"), 5, mode="nearest")
        d = d / ruler[:, None]
        # Not floor = clearly above it. How far away? Better than the guess: see how low in the picture the thing starts.
        high = CAM[1] - Y * d
        thing = (high > LOW[0]) & (high < LOW[1] + .1)
        thing[1:] &= thing[:-1]                                                           # at least two rows
        out = np.full(len(NEAR), NEAR_MAX)
        for j in np.flatnonzero(thing.any(0)):
            y = Y[np.flatnonzero(thing[:, j])[-1], j]
            f = (CAM[1] - LOW[0]) / y
            px, py = CAM[0] + f - FRONT, -X[0, j] * f
            n = int(round((np.arctan2(py, px) / NEAR[-1] + 1) * (len(NEAR) - 1) / 2))
            if .05 < px < 1.4 and 0 <= n < len(NEAR):
                out[n] = min(out[n], np.hypot(px, py))
        return out


def load(threads=4):
    return Depth(threads) if FILE.is_file() else None
