"""People who walk, stop, chat, queue, follow a robot, raise a hand and get in the way.

This is part of the simulated world, so it may use true positions. Robot code never sees this file's data.
Steering: a few times a second every walker compares about 50 possible steps and takes the one that brings them
closest to where they want to go without meeting anybody in the next 3 seconds. Nobody can stand inside somebody else.
"""
import json
import math

import numpy as np

from common.site import ROOT

SIZES = {"child": 1.35, "small": 1.62, "tall": 1.76}
CAST = json.loads((ROOT / "assets/people/cast.json").read_text())       # the drawn people: size, walk and the colours of their clothes
WALK = json.loads((ROOT / "assets/people/walk.json").read_text())       # one recorded step cycle of a man and of a woman
STEP = .02                 # seconds between two calls of step()
THINK = 5                  # every person decides again after this many steps
BODY = .23                 # half the width of a grown-up
AHEAD = 3.0                # seconds that people look ahead
SIDES = np.linspace(-np.pi, np.pi, 17)[1:]


def stride(speed, gait="m"):
    """How large the steps are at this speed: 0 standing, 1 the recorded walk. Same maths as web/js/people.js."""
    k = min(1, speed / .25)
    return min(1, (speed / WALK[gait]["speed"]) ** .55) * k * k * (3 - 2 * k) if speed > 0 else 0


def pose(h, phase, speed, hand, gait="m"):
    """Joint frames of one person, in their own frame: name -> (x, y, z, pitch). The angles come from the recorded walk."""
    s, G = float(h) / 1.75, WALK[gait]
    n, w = G["frames"], stride(float(speed), gait)

    def at(k, ph):
        t = ph / (2 * math.pi) % 1 * n
        i = int(t) % n
        return w * (G[k][i] + (G[k][(i + 1) % n] - G[k][i]) * (t - int(t)))
    legs = {side: (at("thigh", ph), at("shin", ph), ph) for side, ph in (("l", phase), ("r", phase + math.pi))}
    hip = (.02 + max(.44 * math.cos(a) + .44 * math.cos(b) for a, b, _ in legs.values())) * s       # the lower foot is on the floor
    out = {"torso": (0, 0, hip, .04 * float(speed))}
    for side, sg in (("l", 1), ("r", -1)):
        th, sh, ph = legs[side]
        out["thigh_" + side] = (0, sg * .088 * s, hip, th)
        out["shin_" + side] = (-.44 * s * math.sin(th), sg * .088 * s, hip - .44 * s * math.cos(th), sh)
        up = hand and side == "r"
        a, e = (math.pi * .95,) * 2 if up else (at("uarm", ph), at("farm", ph) - .1)
        z = hip + .43 * s
        out["uarm_" + side] = (0, sg * .205 * s, z, a)
        out["farm_" + side] = (-.28 * s * math.sin(a), sg * .205 * s, z - .28 * s * math.cos(a), e)
    return out


def turn(a, b):
    """Shortest turn from angle a to angle b."""
    return (b - a + np.pi) % (2 * np.pi) - np.pi


class People:
    def __init__(self, site, grid, n, rng):
        self.site, self.grid, self.rng, self.n = site, grid, rng, n
        r = rng
        kids, grown = ([c for c in CAST if (c["size"] == "child") == k] for k in (True, False))
        order, self.look = r.permutation(len(grown)), []
        for i in range(n):                                          # everybody once, then again in other colours
            k = i - (i + 1) // 9
            self.look.append(dict(kids[i // 9 % len(kids)] if i % 9 == 8 else grown[order[k % len(grown)]], shade=int(k // len(grown) if i % 9 < 8 else i // 9 // len(kids))))
        self.kind = [c["size"] for c in self.look]
        self.gait = [c["gait"] for c in self.look]
        self.h = np.array([SIZES[k] for k in self.kind])
        self.pace = r.uniform(.75, 1.35, n)
        self.p, self.v, self.want, self.aim = (np.zeros((n, 2)) for _ in range(4))
        self.yaw = r.uniform(-np.pi, np.pi, n)
        self.face = self.yaw.copy()                                 # where a standing person turns to
        self.phase = r.uniform(0, 6, n)
        self.speed = np.zeros(n)
        self.hand, self.talk = np.zeros(n, bool), np.zeros(n, bool)
        self.state = [dict(do="stand", until=r.uniform(0, 20)) for _ in range(n)]
        self.active = np.ones(n, bool)
        spots = np.argwhere(grid.clear > .5) * grid.res
        for i in range(n):                                          # nobody starts inside somebody else
            for _ in range(30):
                self.p[i] = spots[r.integers(len(spots))]
                if i == 0 or np.hypot(*(self.p[:i] - self.p[i]).T).min() > .8:
                    break
        self.bots = np.zeros((0, 2))
        self.t, self.k = 0.0, 0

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
            self.p[i], self.v[i] = at, 0
        if yaw is not None:
            self.yaw[i] = self.face[i] = yaw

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

    # ---- where do I want to go? ----
    def _toward(self, i, goal, speed):
        """Direction along the floor plan towards goal."""
        d = goal - self.p[i]
        m = np.hypot(*d)
        if m < .6:
            return d / max(m, .3) * min(speed, max(.25, 1.6 * m))
        prev = self.grid.field(goal)[1]
        c = np.ravel_multi_index(self.grid.cell(self.p[i]), self.grid.shape)
        for _ in range(5):
            c = prev[c] if prev[c] >= 0 else c
        t = np.array(np.unravel_index(c, self.grid.shape)) * self.grid.res - self.p[i]
        return t / max(np.hypot(*t), 1e-3) * speed

    def _somewhere(self, i):
        """A free place to stand: often beside somebody to chat with, else near one of the stops."""
        r, best = self.rng, None
        taken = np.array([self.state[j].get("goal", self.p[j]) for j in range(self.n) if j != i and self.active[j]] + list(self.bots) + [[-9, -9]])
        alone = [j for j in range(self.n) if j != i and self.active[j] and self.state[j]["do"] == "stand" and 5 < self.state[j]["until"] - self.t < 1e8 and not self.talk[j]]
        for k in range(12):
            if alone and k < 5 and r.random() < .5:
                a = r.uniform(-np.pi, np.pi)
                g = self.p[alone[r.integers(len(alone))]] + .95 * np.array([np.cos(a), np.sin(a)])
            else:
                stops = list(self.site.stops.values())
                g = stops[r.integers(len(stops))][:2] + r.normal(0, 1.1, 2)
            c = self.grid.cell(g)
            g = np.array(c) * self.grid.res
            room = min(np.hypot(*(taken - g).T).min() / .8, self.grid.clear[c] / .4)
            if best is None or room > best[0]:
                best = room, g
            if room >= 1:
                break
        return best[1]

    def _arrive(self, i, hold, waits):
        """Stop here. Two people who stand together turn to each other and talk."""
        self.state[i] = dict(do="stand", until=self.t + hold, waits=waits)
        near = np.where(self.active, np.hypot(*(self.p - self.p[i]).T), 9)
        near[i] = 9
        j = int(near.argmin())
        if near[j] < 1.5 and self.state[j]["do"] == "stand" and not waits:
            d = self.p[j] - self.p[i]
            self.face[i] = np.arctan2(d[1], d[0])
            if self.state[j]["until"] < 1e8 and not self.state[j].get("waits"):
                self.face[j] = self.face[i] + np.pi
                self.talk[i], self.talk[j] = True, False
                self.state[j]["until"] = max(self.state[j]["until"], self.t + .5 * hold)

    def _want(self, i, robots):
        """The step this person would like to take, if nobody were around."""
        s, r = self.state[i], self.rng
        do = s["do"]
        self.hand[i] = do == "hand"
        if do != "stand":
            self.talk[i] = False
        if do == "stand" and s["until"] < 1e8 and not s.get("waits") and len(robots) and np.hypot(*(robots[:, :2] - self.p[i]).T).min() < .75:
            s["until"] = min(s["until"], self.t + 1.5)              # politely make room for a waiting robot
        if do == "hand" and len(robots):                              # whoever calls a robot looks at it
            d = robots[:, :2] - self.p[i]
            d = d[np.hypot(*d.T).argmin()]
            self.face[i] = np.arctan2(d[1], d[0])
        if do in ("stand", "hand"):
            if self.t > s["until"]:
                self.state[i] = dict(do="walk", goal=self._somewhere(i), until=self.t + 90)
            return np.zeros(2)
        if do == "walk":
            left = np.hypot(*(s["goal"] - self.p[i]))
            if left < 1.3 and self.speed[i] < .12:                  # somebody else stands there: stop here
                s["slow"] = s.get("slow", 0) + 1
            if left < .15 or s.get("slow", 0) > 12 or self.t > s["until"]:
                self._arrive(i, s.get("hold", r.uniform(3, 15)), "hold" in s)
                return np.zeros(2)
            return self._toward(i, s["goal"], self.pace[i])
        if do == "queue":
            if self.t > s["until"]:
                self.state[i] = dict(do="stand", until=self.t + 1)
            if np.hypot(*(s["at"] - self.p[i])) < .15:
                f = s["face"] - self.p[i]
                self.face[i] = np.arctan2(f[1], f[0])
                return np.zeros(2)
            return self._toward(i, s["at"], self.pace[i])
        if do == "follow":
            if s["flaky"] and self.t > s["pause"] + 6 and r.random() < s["flaky"] * .04 * THINK / 2:
                s["pause"] = self.t + r.uniform(3, 9)
            if self.t < s["pause"] or s["robot"] >= len(robots):
                return np.zeros(2)
            d = robots[s["robot"]][:2] - self.p[i]
            dist = np.hypot(*d)
            if dist < 1.15:
                self.face[i] = np.arctan2(d[1], d[0])
                return np.zeros(2)
            return self._toward(i, robots[s["robot"]][:2], min(1.3, .9 * (dist - .9)))
        return np.zeros(2)

    def _script(self, i):
        s = self.state[i]
        if not s["pts"]:
            self.state[i] = dict(do="stand", until=self.t + s["hold"])
            return np.zeros(2)
        d = s["pts"][0] - self.p[i]
        if np.hypot(*d) < .12:
            s["pts"].pop(0)
        return d / max(np.hypot(*d), 1e-3) * s["speed"]

    # ---- how do I get there without bumping into anybody? ----
    def _clear(self, p):
        c = np.clip(np.round(p / self.grid.res).astype(int), 0, np.array(self.grid.shape) - 1)
        return self.grid.clear[c[..., 0], c[..., 1]]

    def _choose(self, ids, robots, vbot):
        """Compares possible steps of all these people at once and stores the best in self.aim."""
        W = self.want[ids]
        n = np.hypot(*W.T)
        a = np.arctan2(W[:, 1], W[:, 0])[:, None] + SIDES
        ring = np.stack([np.cos(a), np.sin(a)], -1)
        C = np.concatenate([W[:, None], np.zeros((len(ids), 1, 2)), *(ring * (k * np.maximum(n, .3))[:, None, None] for k in (1, .65, .3))], 1)      # person, choice, xy
        act = np.flatnonzero(self.active)
        slow = np.array([self.state[j]["do"] in ("stand", "hand", "queue", "script") for j in act])
        P, V = np.r_[self.p[act], robots[:, :2]], np.r_[self.v[act], vbot]
        share = np.r_[np.where(slow, 0, .5), np.zeros(len(robots))]                            # another walker gives way too; a robot or a standing person does not
        R = np.r_[np.full(len(act), 2 * BODY + .10), np.full(len(robots), .62)]                # a leg swings about 35 cm ahead of the body
        d = P[None] - self.p[ids][:, None]
        far = np.hypot(d[..., 0], d[..., 1])
        far[ids[:, None] == np.r_[act, np.full(len(robots), -1)][None]] = 99
        near = np.argsort(far, 1)[:, :9]                                                       # the nine nearest matter
        k = np.arange(len(ids))[:, None]
        d, far, R, V, share = d[k, near], far[k, near], R[near], V[near], share[near]
        rel = (C[:, :, None] - share[..., None][:, None] * self.v[ids][:, None, None]) / (1 - share)[:, None, :, None] - V[:, None]
        A, B, cc = (rel ** 2).sum(-1) + 1e-6, (rel * d[:, None]).sum(-1), (far ** 2 - R ** 2)[:, None]
        disc = B * B - A * cc
        t = np.where((disc > 0) & (B > 0), (B - np.sqrt(np.maximum(disc, 0))) / A, 99)         # seconds until they meet
        t = np.where((cc < 0) & (B > 0), .02 + .3 * np.clip(far[:, None] / R[:, None], 0, 1), t)
        meet = np.clip(1 / np.maximum(t, .1) - 1 / AHEAD, 0, None).max(-1)
        wall = sum(k * np.clip(.34 - self._clear(self.p[ids][:, None] + C * s), 0, None) for s, k in ((.25, 14), (.6, 7)))
        left = (W[:, None, 0] * C[..., 1] - W[:, None, 1] * C[..., 0]) / np.maximum(n, .3)[:, None]          # > 0: to the left. People keep right
        cost = np.hypot(*(C - W[:, None]).transpose(2, 0, 1)) + .9 * meet + wall + .06 * np.clip(left, 0, None) + .22 * np.hypot(*(C - self.v[ids][:, None]).transpose(2, 0, 1))
        self.aim[ids] = C[np.arange(len(ids)), cost.argmin(1)]

    def _apart(self, dt, robots):
        """Bodies are solid: whoever is too close is moved apart, gently, so that nothing jumps."""
        act = np.flatnonzero(self.active)
        do = [self.state[i]["do"] for i in act]
        give = np.array([{"script": 0, "stand": .25, "hand": .1, "queue": .25}.get(d, 1.0) for d in do]) + 1e-9
        size = BODY * np.where(self.h[act] < 1.3, .75, 1)
        p = self.p[act]
        d = p[:, None] - p[None]
        r = np.hypot(d[..., 0], d[..., 1]) + 1e-6
        deep = np.clip(size[:, None] + size[None] - r, 0, None)
        np.fill_diagonal(deep, 0)
        if deep.any():
            side = np.where(np.arange(len(act))[:, None] < np.arange(len(act))[None], 1, -1)[..., None] * [1e-3, 1e-3]      # exactly on top of each other
            push = ((d + side) / r[..., None] * (deep * give[:, None] / (give[:, None] + give[None]))[..., None]).sum(1)
        else:
            push = np.zeros_like(p)
        if len(robots):
            d = p[:, None] - robots[None, :, :2]
            r = np.hypot(d[..., 0], d[..., 1]) + 1e-6
            push += (d / r[..., None] * np.clip(.44 - r, 0, None)[..., None]).sum(1) * (give > .01)[:, None]
        m = np.hypot(*push.T)
        push *= (np.minimum(1, .7 * dt / np.maximum(m, 1e-9)) * (give > 1e-6))[:, None]
        q = p + push
        c = self._clear(q)
        for j in np.flatnonzero((c < .2) & (give > .01)):            # and nobody is pushed into a wall
            x, y = np.clip(np.round(q[j] / self.grid.res).astype(int), 1, np.array(self.grid.shape) - 2)
            g = np.array([self.grid.clear[x + 1, y] - self.grid.clear[x - 1, y], self.grid.clear[x, y + 1] - self.grid.clear[x, y - 1]])
            q[j] += g / max(np.hypot(*g), 1e-6) * min(.2 - c[j], .7 * dt)
        self.p[act] = q

    def step(self, dt, robots):
        """robots: true x, y, yaw of every robot."""
        self.t += dt
        self.k += 1
        robots = np.asarray(robots, float).reshape(-1, 3)
        vbot = np.clip((robots[:, :2] - self.bots) / dt, -1, 1) if len(self.bots) == len(robots) else np.zeros((len(robots), 2))
        self.bots = robots[:, :2].copy()
        act = np.flatnonzero(self.active)
        think = []
        for i in act:
            if self.state[i]["do"] == "script":
                self.aim[i] = self._script(i)
            elif (i + self.k) % THINK == 0:
                self.want[i] = self._want(i, robots)
                if self.want[i].any():
                    think.append(i)
                else:
                    self.aim[i] = 0
        if think:
            self._choose(np.array(think), robots, vbot)
        hard = np.array([self.state[i]["do"] == "script" for i in act], bool)
        dv = self.aim[act] - self.v[act]
        m = np.hypot(*dv.T)
        self.v[act] += dv * np.where(hard, min(1, dt * 6), np.minimum(1, np.minimum(dt * 7, 3.0 * dt / np.maximum(m, 1e-6))))[:, None]      # nobody starts or stops at once
        was = self.p[act].copy()
        self.p[act] += self.v[act] * dt
        self._apart(dt, robots)
        sp = np.hypot(*((self.p[act] - was) / dt).T)
        self.speed[act] += (sp - self.speed[act]) * min(1, dt * 8)
        going = np.hypot(*self.v[act].T)
        goal = np.where(going > .15, np.arctan2(self.v[act][:, 1], self.v[act][:, 0]), self.face[act])
        self.face[act] = np.where(going > .15, self.yaw[act], self.face[act])
        self.yaw[act] += np.clip(turn(self.yaw[act], goal) * min(1, dt * 6), -4 * dt, 4 * dt)
        for i in act:
            v, G = float(self.speed[i]), WALK[self.gait[i]]
            if v > .01:                                              # one cycle covers the ground of two steps, so feet do not slide
                self.phase[i] += 2 * math.pi * dt * min(1.6, v / max(G["cycle"] * .8 * self.h[i] / 1.75 * stride(v, self.gait[i]), 1e-3))
