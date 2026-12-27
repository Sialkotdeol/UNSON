"""People who walk, stop, chat, queue, follow a robot, raise a hand and get in the way.

This is part of the simulated world, so it may use true positions. Robot code never sees this file's data.
"""
import math

import numpy as np

SKIN = ["#F0C8A0", "#D9A47A", "#B97F55", "#8D5A3A", "#6B4229"]
SHIRT = ["#C8553D", "#2F6690", "#E9C46A", "#4F772D", "#7B2D8B", "#EDEDED", "#D17A9B", "#3A506B", "#E07A2F", "#5B8E7D"]
TROUSER = ["#2B2D42", "#3D405B", "#5C4B3C", "#1F2A36", "#6C757D"]
HAIR = ["#17120F", "#2A1C14", "#4A2F1D", "#8A8A8A"]
SIZES = {"child": 1.18, "small": 1.58, "tall": 1.74}


def pose(h, phase, speed, hand):
    """Joint frames of one person, in their own frame: name -> (x, y, z, pitch). Same maths as web/js/people.js."""
    h, phase, speed = float(h), float(phase), float(speed)
    s = h / 1.75
    A = min(.48, .12 + .27 * speed) if speed > .05 else 0
    hip = (.90 - .10 * A * abs(math.sin(phase)) ** 2) * s
    out = {"torso": (0, 0, hip, .04 * speed)}
    for side, sg, ph in (("l", 1, phase), ("r", -1, phase + math.pi)):
        th = -A * math.sin(ph)                                    # negative pitch swings the leg forward
        kn = A * 1.5 * max(0, math.cos(ph)) ** 1.5                # bend the knee while the leg moves forward
        out["thigh_" + side] = (0, sg * .088 * s, hip, th)
        out["shin_" + side] = (-.44 * s * math.sin(th), sg * .088 * s, hip - .44 * s * math.cos(th), th + kn)
        up = hand and side == "r"
        a = math.pi * .95 if up else .75 * A * math.sin(ph)
        sh = (0, sg * .205 * s, hip + .43 * s)
        e = a if up else a - .15 - .5 * A
        out["uarm_" + side] = (*sh, a)
        out["farm_" + side] = (sh[0] - .28 * s * math.sin(a), sh[1], sh[2] - .28 * s * math.cos(a), e)
    return out


class People:
    def __init__(self, site, grid, n, rng):
        self.site, self.grid, self.rng, self.n = site, grid, rng, n
        r = rng
        self.kind = ["child" if i % 9 == 8 else r.choice(["small", "tall"]) for i in range(n)]
        self.h = np.array([SIZES[k] for k in self.kind])
        self.look = [dict(skin=r.choice(SKIN), shirt=r.choice(SHIRT), trousers=r.choice(TROUSER), hair=r.choice(HAIR),
                          style=r.choice(["short", "long"]), size=self.kind[i]) for i in range(n)]
        self.pace = r.uniform(.6, 1.35, n)
        self.p = np.zeros((n, 2))
        self.v = np.zeros((n, 2))
        self.yaw = r.uniform(-np.pi, np.pi, n)
        self.phase = r.uniform(0, 6, n)
        self.speed = np.zeros(n)
        self.hand = np.zeros(n, bool)
        self.state = [dict(do="stand", until=r.uniform(0, 20)) for _ in range(n)]
        self.active = np.ones(n, bool)
        spots = np.argwhere(grid.clear > .5) * grid.res
        for i in range(n):
            self.p[i] = spots[r.integers(len(spots))]
        self.t = 0.0

    # ---- things the world or the tests can ask for ----
    def set_active(self, k):
        self.active[:] = np.arange(self.n) < k

    def guest(self, i, robot, at=None, loses_interest=0.0):
        self.state[i] = dict(do="follow", robot=robot, flaky=loses_interest, pause=0)
        self.active[i] = True
        if at is not None:
            self.p[i] = at

    def script(self, i, points, speed, then="stand", hold=5):
        """Walk or run along fixed points, ignoring everything (used for the hard tests)."""
        self.state[i] = dict(do="script", pts=[np.array(q, float) for q in points], speed=speed, hold=hold)
        self.active[i] = True
        self.p[i] = points[0]

    def raise_hand(self, i, seconds=40):
        self.state[i] = dict(do="hand", until=self.t + seconds)

    def stand(self, i, at=None, yaw=None, seconds=1e9):
        self.active[i] = True
        self.state[i] = dict(do="stand", until=self.t + seconds)
        if at is not None:
            self.p[i] = at
        if yaw is not None:
            self.yaw[i] = yaw

    def make_queue(self, k):
        q = self.site.d["queue"]
        ids = [i for i in range(self.n) if self.active[i] and self.state[i]["do"] in ("stand", "walk")][:k]
        for j, i in enumerate(ids):
            at = np.array(q["head"]) + j * np.array(q["step"])
            self.state[i] = dict(do="queue", at=at, face=np.array(q["head"]) - np.array(q["step"]), until=self.t + 240)

    def end_queue(self):
        for s in self.state:
            if s["do"] == "queue":
                s["until"] = 0

    # ---- moving ----
    def _toward(self, i, goal, speed):
        """Direction along the floor plan towards goal."""
        d = goal - self.p[i]
        if np.hypot(*d) < .6:
            return d / max(np.hypot(*d), .3) * speed
        f, prev = self.grid.field(goal)
        c = np.ravel_multi_index(self.grid.cell(self.p[i]), self.grid.shape)
        for _ in range(4):
            c = prev[c] if prev[c] >= 0 else c
        t = np.array(np.unravel_index(c, self.grid.shape)) * self.grid.res - self.p[i]
        return t / max(np.hypot(*t), 1e-3) * speed

    def _want(self, i, robots):
        s, r = self.state[i], self.rng
        do = s["do"]
        self.hand[i] = do == "hand"
        if do == "stand" and s["until"] < 1e8 and not s.get("waits") and len(robots) and np.hypot(*(robots[:, :2] - self.p[i]).T).min() < .75:
            s["until"] = min(s["until"], self.t + 1.5)              # politely make room for a waiting robot
        if do in ("stand", "hand"):
            if self.t > s["until"]:
                stops = list(self.site.stops.values())
                g = stops[r.integers(len(stops))][:2] + r.normal(0, .8, 2)
                self.state[i] = dict(do="walk", goal=np.array(self.grid.cell(g)) * self.grid.res, until=self.t + 90)
            return np.zeros(2)
        if do == "walk":
            if np.hypot(*(s["goal"] - self.p[i])) < .4 or self.t > s["until"]:
                self.state[i] = dict(do="stand", until=self.t + s.get("hold", r.uniform(4, 25)), waits="hold" in s)
                near = np.hypot(*(self.p - self.p[i]).T)
                near[i] = 9
                if near.min() < 1.6:                        # chat with whoever is close
                    d = self.p[near.argmin()] - self.p[i]
                    self.yaw[i] = np.arctan2(d[1], d[0])
            return self._toward(i, s["goal"], self.pace[i])
        if do == "queue":
            if self.t > s["until"]:
                self.state[i] = dict(do="stand", until=self.t + 1)
            d = s["at"] - self.p[i]
            if np.hypot(*d) < .15:
                f = s["face"] - self.p[i]
                self.yaw[i] = np.arctan2(f[1], f[0])
                return np.zeros(2)
            return self._toward(i, s["at"], self.pace[i])
        if do == "follow":
            if s["flaky"] and self.t > s["pause"] + 6 and r.random() < s["flaky"] * .02:
                s["pause"] = self.t + r.uniform(3, 9)
            if self.t < s["pause"] or s["robot"] >= len(robots):
                return np.zeros(2)
            q = robots[s["robot"]]
            d = q[:2] - self.p[i]
            dist = np.hypot(*d)
            if dist < 1.15:
                self.yaw[i] = np.arctan2(d[1], d[0])
                return np.zeros(2)
            return self._toward(i, q[:2], min(1.3, .9 * (dist - .9)))
        if do == "script":
            if not s["pts"]:
                self.state[i] = dict(do="stand", until=self.t + s["hold"])
                return np.zeros(2)
            d = s["pts"][0] - self.p[i]
            if np.hypot(*d) < .12:
                s["pts"].pop(0)
            return d / max(np.hypot(*d), 1e-3) * s["speed"]
        return np.zeros(2)

    def step(self, dt, robots):
        """robots: true x, y, yaw of every robot."""
        self.t += dt
        act = np.flatnonzero(self.active)
        for i in act:
            w = self._want(i, robots)
            if self.state[i]["do"] != "script":
                moving = np.hypot(*w) > .05
                for others, reach, gain in ((self.p[act], .75, 1.1), (robots[:, :2], .8, .9)):
                    d = self.p[i] - others
                    r = np.hypot(*d.T) + 1e-6
                    k = (r > 1e-4) & (r < reach)
                    if k.any() and (moving or r[k].min() < .42):
                        side = np.c_[-d[k][:, 1], d[k][:, 0]] * .5          # step around, always to the same side
                        w = w + (((d[k] + side) / r[k][:, None]) * (gain * (1 - r[k] / reach))[:, None]).sum(0)
                c = min(max(round(self.p[i][0] / self.grid.res), 0), self.grid.shape[0] - 1), min(max(round(self.p[i][1] / self.grid.res), 0), self.grid.shape[1] - 1)
                if self.grid.clear[c] < .3:                                 # keep out of walls
                    x, y = np.clip(c, 1, np.array(self.grid.shape) - 2)
                    g = np.array([self.grid.clear[x + 1, y] - self.grid.clear[x - 1, y], self.grid.clear[x, y + 1] - self.grid.clear[x, y - 1]])
                    w = w + g * 2.5
                n = np.hypot(*w)
                w = w * min(1, 1.5 / max(n, 1e-6)) if n > .06 else np.zeros(2)
            if self.state[i]["do"] != "script" and len(robots):         # nobody walks straight into a robot
                d = robots[:, :2] - self.p[i]
                r = np.hypot(*d.T)
                for q, m in zip(d[r < .7], r[r < .7]):
                    toward = max(0, w @ q / m)
                    w = w - toward * q / m * (1.0 if m < .6 else .6) + np.array([q[1], -q[0]]) / m * min(toward, .6)   # step around it
                    if toward > .1:
                        self.v[i] -= max(0, self.v[i] @ q / m) * q / m * .5
            self.v[i] += (w - self.v[i]) * min(1, dt * 6)
            if self.state[i]["do"] != "script" and len(robots):         # whatever pushes them, people do not walk through a robot they see
                for q in robots[:, :2] - self.p[i]:
                    m = np.hypot(*q)
                    if m < .60:                            # a leg swings about 35 cm ahead
                        self.v[i] -= max(0, self.v[i] @ q / m) * q / m
            self.p[i] += self.v[i] * dt
            sp = np.hypot(*self.v[i])
            self.speed[i] += (sp - self.speed[i]) * min(1, dt * 8)
            if sp > .15:
                e = (np.arctan2(self.v[i][1], self.v[i][0]) - self.yaw[i] + np.pi) % (2 * np.pi) - np.pi
                self.yaw[i] += e * min(1, dt * 6)
            A = min(.48, .12 + .27 * self.speed[i])
            self.phase[i] += dt * 2 * np.pi * self.speed[i] / (4 * .84 * self.h[i] / 1.75 * np.sin(A)) if self.speed[i] > .05 else 0
