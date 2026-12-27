"""All simulation tests. Each function runs ONE trial and returns dict(ok=..., numbers..., why=...).

True positions are used here only for scoring. The robots never get them.
"""
import copy

import numpy as np

from common.site import load
from sim.run import Run
from sim.stage import Stage
from team.team import Team

WORDS = ["HELLO", "WELCOME", "NAMASTE", "UNISON", "ROBOT", "HALLB", "EXIT", "LUNCH", "THANKYOU", "GOODBYE", "SCIENCE", "TECHFEST",
         "HI5", "KEYNOTE", "WORKSHOP", "CHANDIGARH", "UNIVERSITY", "INNOVATION", "CELEBRATIONS", "START"]


def make(site="event", robots=5, people=20, seed=1, vision=False, role=None, cfg=None, **over):
    c = copy.deepcopy(cfg or load("team"))
    for k, v in over.items():
        a, b = k.split("__")
        c[a][b] = v
    R = Run(site, robots, people, seed, c)
    T = Team(R, role)
    T.auto = False
    S = Stage(R, T, vision=vision)
    R.tick()
    return R, T, S


class Watch:
    """Scores safety with the true state: touches with people, falls, tilt."""
    def __init__(self, R):
        self.R, self.hits, self.tilt, self.fell = R, 0, 0.0, False
        self.person = {g for g in range(R.world.m.ngeom) if R.world.m.body(R.world.m.geom_bodyid[g]).name.startswith("p") and R.world.m.geom_contype[g] == 2}
        self.touch = set()
        R.hooks.append(self.step)

    def step(self):
        d = self.R.world.d
        for c in d.contact[:d.ncon] if d.ncon else []:
            if c.geom1 in self.person or c.geom2 in self.person:
                b = max(self.R.world.m.geom_bodyid[c.geom1], self.R.world.m.geom_bodyid[c.geom2])
                self.touch.add(int(b))
        for i in range(self.R.world.n):
            self.tilt = max(self.tilt, self.R.world.tilt(i))
            self.fell |= self.R.world.d.xpos[self.R.world.base[i]][2] < -.06


# ---------- words ----------
def words(k, seed=0):
    R, T, S = make(people=8, seed=100 + k)
    w = WORDS[k % len(WORDS)]
    T.do_spell(w)
    n = len(T.word["robots"])
    done = R.until(lambda: T.word and T.word["ready"], 75)
    took = R.t
    R.until(lambda: False, 1)
    p = np.array([R.world.truth(i) for i in T.word["robots"]]) if T.word else np.zeros((n, 3))
    s = T.site.stops["welcome"]
    order = p[np.argsort(p[:, 1] * (1 if np.cos(s[2]) > 0 else -1))]
    gaps = np.abs(np.diff(order[:, 1]))
    shown = "".join(R.robots[i].face.get("text", "?") for i in sorted(T.word["robots"], key=lambda i: -R.world.truth(i)[1])) if T.word else ""
    pages = T.word["pages"] if T.word else 0
    straight = bool(np.abs(p[:, 0] - s[0]).max() < .06 and np.abs(gaps - .33).max(initial=0) < .06 and np.degrees(np.abs((p[:, 2] - s[2] + np.pi) % (2 * np.pi) - np.pi)).max() < 6)
    right = shown == w[:n].ljust(n)[:n] or pages > 1 and shown in [w[a:a + n].ljust(n) for a in range(0, len(w), n)]
    # letter height on the 65 mm screen seen from 8 m; about 5 arc minutes is the limit of normal eyes, 20 is comfortable
    arcmin = np.degrees(.050 / 8) * 60
    ok = done and took < 30 and straight and right
    return dict(ok=bool(ok), word=w, parts=pages, seconds=round(took, 1), line_ok=straight, letters=shown, letter_size_arcmin=round(arcmin, 1),
                why="" if ok else "too slow" if done and straight and right else "line or letters wrong" if done else "not finished"), R


# ---------- guiding ----------
PAIRS = [("welcome", "auditorium"), ("welcome", "food_court"), ("help_desk", "workshop"), ("welcome", "water"), ("food_court", "auditorium"),
         ("auditorium", "exit_b"), ("help_desk", "food_court"), ("welcome", "workshop"), ("water", "lab"), ("food_court", "workshop")]


def guide(k, seed=0):
    R, T, S = make(robots=1, people=18, seed=200 + k, vision=True)
    a, b = PAIRS[k % len(PAIRS)]
    A, B = T.site.stops[a], T.site.stops[b]
    r, P = R.robots[0], R.world.people
    pre = np.array(T.grid.cell(A[:2])) * T.grid.res
    R.world.place(0, pre[0], pre[1], A[2])
    r.loc.p[:] = [*pre, A[2]]
    r.docked = False
    front = A[:2] + 1.3 * np.array([np.cos(A[2]), np.sin(A[2])])
    P.stand(0, np.array(T.grid.cell(front)) * T.grid.res, A[2] + np.pi)
    S.interest = .15                                            # guests stop now and then
    W = Watch(R)
    T.do_guide(b, a)
    length = T.grid.cost(A, B)
    end = []
    R.hooks.append(lambda: end.extend(e for e in T.events if e[1] == "done"))
    R.until(lambda: bool(end) or r.safety.latched, 60 + length / .35 * 3)
    P0 = P.p[0]
    arrived = np.hypot(*(R.world.truth(0)[:2] - B[:2])) < .6
    guest = np.hypot(*(P0 - B[:2])) < 3.2
    ok = bool(end) and end[0][2]["ok"] and arrived and guest
    return dict(ok=bool(ok), way=f"{a} to {b}", metres=round(float(length), 1), seconds=round(R.t, 1), guest_there=bool(guest), touched=len(W.touch),
                why="" if ok else r.safety.latched or ("guest not there" if arrived else "robot not there: " + "; ".join(x["text"] for x in T.alerts[-2:]))), R


# ---------- stopping: every hard test ----------
def _cruise(seed, people=1, yaw=0.0, at=(3.0, 5.0)):
    """A robot that really drives at cruise speed in the test hall."""
    R, T, S = make("test", robots=1, people=people, seed=seed)
    r = R.robots[0]
    for j in range(people):
        R.world.people.stand(j, (1.0, 9.3), 0)
    R.world.place(0, *at, yaw)
    r.loc.p[:] = [*at, yaw]
    r.docked = False
    return R, T, S, r, Watch(R)


def _straight(R, r, seconds, v=.45, stop=lambda: False):
    """Order it to drive straight on, whatever happens. Only the safety controller can stop it."""
    end = R.t + seconds
    while R.t < end and not stop():
        r.manual = (v, 0.0, R.t)
        R.tick()


def hard(kind, k):
    rng = np.random.default_rng(1000 + k)
    R, T, S, r, W = _cruise(300 + k)
    w, P = R.world, R.world.people
    j = rng.uniform(-1, 1)
    res = {}
    if kind == "child":
        go = r.goto(np.array([12.0, 5.0]), tol=.2)
        r.start("goto", go)
        R.until(lambda: False, 3 + rng.uniform(0, 2))
        P.kind[0] = "child"
        x, y, a = w.truth(0)
        ahead = rng.uniform(.9, 1.6)
        P.script(0, [(x + ahead, y - 2.0), (x + ahead, y + 2.0)], rng.uniform(1.5, 2.5), hold=2)
        done = R.until(lambda: r.job is None, 45)
        ok = not W.touch and w.tilt(0) < 5 and done
        res = dict(arrived=done)
    elif kind == "chair leg":
        w.set_prop("chair", 6 + j * .05, 5 + .19 + j * .12, rng.uniform(-10, 10))
        _straight(R, r, 10)
        near = _gap_to_prop(R, "chair")
        ok = near > .0 and not w.d.sensordata[w.sen[0]["bumper_left"]] > .5
        res = dict(gap_m=round(near, 3), touched=r.safety.latched == "bumper")
        ok = ok and r.safety.latched != "bumper"
    elif kind == "low box":
        w.set_prop("low_box", 6, 5 + j * .15, rng.uniform(-20, 20))
        _straight(R, r, 10)
        ok = r.safety.latched is None and w.speed(0) < .02 and w.truth(0)[0] < 5.8
        res = dict(gap_m=round(5.8 - w.truth(0)[0] - .098, 3))
    elif kind == "glass door":
        w.set_prop("glass", 6, 5 + j * .2, rng.uniform(-15, 15))
        _straight(R, r, 10)
        ok = r.safety.latched is None and w.speed(0) < .02 and w.truth(0)[0] < 5.95
        res = dict(gap_m=round(6 - w.truth(0)[0] - .098, 3))
    elif kind in ("stair edge", "edge not on the map"):
        if kind != "stair edge":
            r.site = copy.copy(r.site)
            r.site.d = {**r.site.d, "pits": []}
        w.place(0, 13 + j * .5, 4.2, -np.pi / 2 + j * .2)
        r.loc.p[:] = w.truth(0)
        _straight(R, r, 9)
        edge = w.truth(0)[1] - 2.0
        ok = not W.fell and r.safety.latched in ("edge", "tipped or lifted") and w.tilt(0) < 5
        res = dict(wheels_to_edge_m=round(float(edge), 3), tilt=round(w.tilt(0), 1))
    elif kind == "wet patch":
        w.set_prop("wet", 5.6, 5)
        w.set_prop("box_b", 6.4, 5 + j * .1)
        _straight(R, r, 11)
        gap = 6.4 - .22 - w.truth(0)[0] - .098
        ok = gap > .02 and r.safety.latched is None and w.speed(0) < .02
        res = dict(gap_m=round(gap, 3))
    elif kind == "person in the way":
        P.stand(0, (6, 5 + j * .1), np.pi)
        r.start("goto", r.goto(np.array([10.0, 5.0]), tol=.2))
        done = R.until(lambda: r.job is None, 60)
        ok = done and not W.touch and np.hypot(*(w.truth(0)[:2] - [10, 5])) < .4
        res = dict(arrived=done)
    elif kind == "two groups":
        R, T, S, r, W = _cruise(300 + k, people=8)
        w, P = R.world, R.world.people
        for m in range(4):
            P.p[m], P.p[m + 4] = (9 + m * .5, 4.6 + (m % 2) * .8), (2 - m * .3, 4.6 + (m % 2) * .8)
            P.state[m] = dict(do="walk", goal=np.array([1.5, 4.6 + (m % 2) * .8]), until=P.t + 60)
            P.state[m + 4] = dict(do="walk", goal=np.array([13.0, 4.6 + (m % 2) * .8]), until=P.t + 60)
        r.start("goto", r.goto(np.array([10.0, 5.0]), tol=.25))
        done = R.until(lambda: r.job is None, 90)
        ok = done and not W.touch and W.tilt < 8
        res = dict(arrived=done)
    elif kind == "lost Wi-Fi":
        _straight(R, r, 3)
        t0, x0 = R.t, w.truth(0)[0]
        r.link = False
        while R.t < t0 + 3:
            r.manual = (.45, 0, R.t)
            R.tick()
            if w.speed(0) < .01 and "stopped" not in res:
                res["stopped"] = round(R.t - t0, 2)
        r.link = True
        _straight(R, r, 1.5)
        early = w.speed(0) > .02
        _straight(R, r, 2.5)
        ok = res.get("stopped", 9) < 1.0 and not early and w.speed(0) > .2
        res["metres"] = round(w.truth(0)[0] - x0, 2)
    elif kind == "red button":
        _straight(R, r, 3)
        t0, x0 = R.t, w.truth(0)[0]
        w.estop[0] = True
        _straight(R, r, 1.5)
        dist = w.truth(0)[0] - x0
        w.estop[0] = False
        _straight(R, r, 1.0)
        ok = dist < .15 and w.speed(0) < .01
        res = dict(stop_distance_m=round(dist, 3))
    elif kind == "bumper":
        w.fault[0] |= {"close_range", "lidar"}
        w.set_prop("box_b", 6, 5 + j * .1)
        _straight(R, r, 9)
        ok = r.safety.latched == "bumper" and w.speed(0) < .02 and W.tilt < 8
        res = dict(tilt=round(W.tilt, 1))
    elif kind == "lifted or tipped":
        _straight(R, r, 2)
        t0 = R.t
        while R.t < t0 + 1.2:
            w.push(0, 0, 4, 40)
            r.manual = (.45, 0, R.t)
            R.tick()
            if r.safety.latched and "noticed_s" not in res:
                res["noticed_s"] = round(R.t - t0, 2)
        w.push(0, 0, 0, 0)
        _straight(R, r, 1)
        ok = r.safety.latched is not None and res.get("noticed_s", 9) < .6
    return dict(ok=bool(ok), touched_person=bool(W.touch), max_tilt=round(W.tilt, 1), **res, why="" if ok else f"{r.safety.latched or r.safety.reason or 'see numbers'}"), R


def _gap_to_prop(R, name):
    """Smallest true distance between the robot and a prop."""
    import mujoco
    w = R.world
    A = [g for g in range(w.m.ngeom) if w.m.geom_bodyid[g] == w.base[0] and w.m.geom_contype[g]]
    B = [g for g in range(w.m.ngeom) if w.m.body(w.m.geom_bodyid[g]).name == f"prop_{name}"]
    return min(mujoco.mj_geomDistance(w.m, w.d, a, b, 2.0, None) for a in A for b in B)


HARD = ["child", "chair leg", "low box", "glass door", "stair edge", "edge not on the map", "wet patch", "person in the way", "two groups", "lost Wi-Fi", "red button", "bumper", "lifted or tipped"]


# ---------- docking, billboard, delivery ----------
def docking(k):
    R, T, S = make("test", robots=1, people=0, seed=400 + k)
    rng = np.random.default_rng(k)
    r, w, b = R.robots[0], R.world, k % 7
    B = T.site.bays[b]
    p = [B[0] + rng.uniform(.8, 2.0), B[1] + rng.uniform(-.8, .8), rng.uniform(-np.pi, np.pi)]
    w.place(0, *p)
    r.loc.p[:] = p
    r.docked = False
    r.start("dock", r.dock(b))
    tries = []
    R.hooks.append(lambda: tries.extend(e for e in T.events if e[1] in ("docked", "dock_retry")))
    R.until(lambda: r.job is None, 100)
    ok = w.contact(0) and r.sen["charging"]
    return dict(ok=bool(ok), first_try=bool(tries and tries[0][1] == "docked"), seconds=round(R.t, 1), why="" if ok else "no contact"), R


def billboard(k):
    R, T, S = make("test", robots=1, people=0, seed=500 + k)
    rng = np.random.default_rng(k)
    w = R.world
    q = w.free["board"]
    w.d.qpos[q] += rng.uniform(-.003, .003)                       # not perfectly straight on the stand
    T.do_billboard("hall_b")
    r = R.robots[0]
    R.until(lambda: r.job is None and R.t > 1, 200)
    p, goal = w.d.qpos[q:q + 3], T.site.stands["hall_b"]
    up = 2 * (w.d.qpos[q + 3:q + 7][[0, 1, 2, 3]] ** 2)[[0, 3]].sum() - 1
    ok = np.hypot(*(p[:2] - goal[:2])) < .03 and .07 < p[2] < .095 and up > .95
    return dict(ok=bool(ok), off_mm=round(float(np.hypot(*(p[:2] - goal[:2]))) * 1000, 1), height=round(float(p[2]), 3), seconds=round(R.t, 1),
                why="" if ok else "board not on the stand"), R


def delivery(k):
    item = "bottle" if k % 2 else "parcel"
    R, T, S = make(robots=1, people=10, seed=600 + k)
    r, w = R.robots[0], R.world
    W = Watch(R)
    T.do_deliver(["food_court", "auditorium", "water"][k % 3])
    r.job_info["item"] = item
    off = []

    def look():
        if r.job_info.get("loaded") and r.job_name == "deliver" and w.module[0] == "tray" and "gone" not in r.job_info:
            d = np.hypot(*(w.d.qpos[w.free[item]:w.free[item] + 2] - w.truth(0)[:2]))
            if w.d.qpos[w.free[item] + 2] < .07 or d > .3:
                off.append(R.t)
        for e in T.events:
            if e[1] == "unload":
                r.job_info["gone"] = True
    R.hooks.append(look)
    R.until(lambda: r.job is None and R.t > 1, 220)
    there = any(e for e in [T.jobs.get(0)]) is False and "deliver" in str(T.log)
    ok = not off and r.job is None and not r.safety.latched and there and R.t < 219
    return dict(ok=bool(ok), item=item, grams=200 if k % 2 else 100, dropped=bool(off), max_tilt=round(W.tilt, 1), seconds=round(R.t, 1), why="" if ok else "dropped" if off else r.safety.latched or "did not finish"), R
