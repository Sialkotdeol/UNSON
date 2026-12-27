"""Runs a trained network on a robot. It gets only sensor data, and the safety controller still checks everything it wants."""
import numpy as np
import onnxruntime as ort

from common.site import ROOT


class Policy:
    def __init__(self, name):
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        self.net, self.prev = ort.InferenceSession(str(ROOT / f"models/policy_{name}.onnx"), o, providers=["CPUExecutionProvider"]), None

    def act(self, obs):
        return self.net.run(None, {"obs": np.atleast_2d(obs).astype(np.float32)})[0][0]


class CrowdPolicy(Policy):
    def __call__(self, ranges, target, left, v, w, top):
        from train.envs import Crowd, sectors
        now = sectors(ranges)[0]
        o = Crowd.make_obs(now, now if self.prev is None else self.prev, target, left, v, w, top)
        self.prev = now
        return map(float, Crowd.decode(self.act(o), top))


class DockPolicy(Policy):
    def __call__(self, x_left, y, th, v, w, top):
        from train.envs import Dock
        a, b = Dock.decode(self.act(Dock.make_obs(x_left, y, th, v, w)), top)
        return min(float(a), .012 + max(x_left, 0) * .9), float(b)


class LeadPolicy(Policy):
    k, out = 0, 1.0

    def __call__(self, gap, v):
        """Called 50 times a second, decides 10 times a second."""
        from train.envs import Lead
        if self.k % 5 == 0:
            old = gap if self.prev is None else self.prev
            self.prev = .7 * old + .3 * gap
            self.out = float(Lead.decode(self.act(Lead.make_obs(self.prev, (self.prev - old) / .1 * .3, v, 0))))
        self.k += 1
        return self.out


KINDS = {"crowd": CrowdPolicy, "dock": DockPolicy, "stand": DockPolicy, "lead": LeadPolicy}


def load_policy(name):
    return KINDS[name](name) if name in KINDS and (ROOT / f"models/policy_{name}.onnx").is_file() else None
