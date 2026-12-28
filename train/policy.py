"""Runs a trained network side by side with the normal code. Each step both give an answer. The AI answer is used while it stays
close to the normal one, otherwise the normal one is used. It gets only sensor data, and the safety controller still checks the result."""
import numpy as np
import onnxruntime as ort

from common.site import ROOT


SECTORS, REACH = 48, 3.5


# ---------- what goes into a network and what comes out: the same for training and for the robot ----------
def sectors(ranges):
    """Nearest thing in each of 48 directions, 1 = far. Works for the real scan (0 = nothing seen) and for training."""
    r = np.atleast_2d(ranges)
    r = np.where(r > 0, r, REACH)
    k = r.shape[1] // SECTORS
    r = np.roll(r, k // 2, 1)[:, :k * SECTORS] if r.shape[1] % SECTORS == 0 else np.stack([q.min(1) for q in np.array_split(np.roll(r, k // 2, 1), SECTORS, 1)], 1)
    r = r.reshape(len(r), SECTORS, -1).min(2)
    return np.minimum(r, REACH) / REACH


def crowd_obs(now, prev, target, left, v, w, top):
    return np.concatenate([now, prev, target, np.stack([np.minimum(left, 4) / 4, v * 2, w / 1.5, top * 2], -1)], -1).astype(np.float32)


def crowd_act(a, top):
    """Network output (-1..1) to speeds."""
    return (np.clip(a[..., 0], -1, 1) + 1) / 2 * top, np.clip(a[..., 1], -1, 1) * 1.5


def dock_obs(x, y, th, v, w):
    return np.stack([np.asarray(x) * 2, np.asarray(y) * 12, np.asarray(th) * 5, np.asarray(v) * 8, np.asarray(w)], -1).astype(np.float32)


def dock_act(a, top=.08):
    return .012 + (np.clip(a[..., 0], -1, 1) + 1) / 2 * (top - .012), np.clip(a[..., 1], -1, 1) * .7


def lead_obs(gap, rate, v, waited, straight=1.0):
    return np.stack([np.asarray(gap) - 1.3, np.asarray(rate), np.asarray(v) * 2, np.asarray(waited) / 3, np.broadcast_to(straight, np.shape(gap))], -1).astype(np.float32)


def lead_act(a, top=1.0):
    return (np.clip(a[..., 0], -1, 1) + 1) / 2 * top


# ---------- on the robot ----------
class Policy:
    alone = False                                              # only for the comparison: use the AI answer without the check
    trust = 0.0                                                # how far it may differ from the normal answer
    n = used = 0                                               # answers given, answers used

    def __init__(self, name):
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.net, self.prev = ort.InferenceSession(str(ROOT / f"models/policy_{name}.onnx"), o, providers=["CPUExecutionProvider"]), None

    def act(self, obs):
        return self.net.run(None, {"obs": np.atleast_2d(obs).astype(np.float32)})[0][0]

    def pick(self, idea, good, normal):
        self.n, self.used = self.n + 1, self.used + bool(good)
        return idea if good or self.alone else normal


class CrowdPolicy(Policy):
    trust = .4                                                 # in the cost of robot/drive.py

    def idea(self, ranges, target, left, v, w, top):
        now = sectors(ranges)[0]
        o = crowd_obs(now, now if self.prev is None else self.prev, target, left, v, w, top)
        self.prev = now
        return tuple(map(float, crowd_act(self.act(o), top)))


class DockPolicy(Policy):
    trust = .3                                                 # rad/s

    def __call__(self, x_left, y, th, v, w, top, normal):
        a, b = dock_act(self.act(dock_obs(x_left, y, th, v, w)), top)
        idea = min(float(a), .012 + max(x_left, 0) * .9), float(b)
        return self.pick(idea, abs(idea[1] - normal[1]) < self.trust, normal)


class LeadPolicy(Policy):
    k, out, trust = 0, 1.0, .3                                 # part of full pace

    def __call__(self, gap, v, normal):
        """Called 50 times a second, decides 10 times a second."""
        if self.k % 5 == 0:
            old = gap if self.prev is None else self.prev
            self.prev = .7 * old + .3 * gap
            self.out = float(lead_act(self.act(lead_obs(self.prev, (self.prev - old) / .1 * .3, v, 0))))
        self.k += 1
        return self.pick(self.out, abs(self.out - normal) < self.trust, normal)


KINDS = {"crowd": CrowdPolicy, "dock": DockPolicy, "stand": DockPolicy, "lead": LeadPolicy}


def load_policy(name):
    return KINDS[name](name) if name in KINDS and (ROOT / f"models/policy_{name}.onnx").is_file() else None
