"""All simulation tests. Each function runs ONE trial and returns dict(ok=..., numbers..., why=...).

True positions are used here only for scoring. The robots never get them.
"""
import copy

import numpy as np

from common.site import load
from robot.safety import BEAM
from sim.run import Run
from sim.stage import Stage
from team.team import Team

WORDS = ["HELLO", "WELCOME", "NAMASTE", "UNISON", "ROBOT", "HALLB", "EXIT", "LUNCH", "THANKYOU", "GOODBYE", "SCIENCE", "TECHFEST",
         "HI5", "KEYNOTE", "WORKSHOP", "CHANDIGARH", "UNIVERSITY", "INNOVATION", "CELEBRATIONS", "START"]


def backup(k):
    """The low sensor is broken. With the camera alone the robot must stop for a low box, and still get somewhere when the way is free."""
    R, T, S, r, W = _cruise(700 + k, vision=True)
    w = R.world
    w.fault[0].add("close_range")
    rng = np.random.default_rng(k)
    if k % 4 == 3:                                              # free way
        _straight(R, r, 20)
        ok = w.truth(0)[0] > 5.5
        return dict(ok=bool(ok), metres=round(w.truth(0)[0] - 3, 2), seconds=round(R.t, 1), why="" if ok else "stopped for nothing"), R
    w.set_prop("low_box", 5.2, 5 + rng.uniform(-.1, .1), rng.uniform(-20, 20))
    _straight(R, r, 16)
    gap = _gap_to_prop(R, "low_box")
    ok = r.safety.latched is None and .02 < gap < .8 and w.speed(0) < .02            # it must stop for the box, not long before it
    return dict(ok=bool(ok), gap_m=round(gap, 2), seconds=round(R.t, 1), why="" if ok else r.safety.latched or f"gap {gap:.2f} m"), R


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
    for j in range(1, P.n):                                      # nobody may start inside the robot
        if np.hypot(*(P.p[j] - pre)) < .6:
            P.stand(j, T.site.stops["first_aid"][:2], 0)
    R.world._pose_people()
    S.interest = .15                                            # guests stop now and then
    W = Watch(R)
    T.do_guide(b, a)
    length = T.grid.cost(A, B)
    end = []
    who = [0]                                                   # the person who really came along (a passer-by may be closer)
    R.hooks.append(lambda: (end.extend(e for e in T.events if e[1] == "done"), who.__setitem__(0, S.guest.get(0, who[0]))))
    R.until(lambda: bool(end) or r.safety.latched, 60 + length / .35 * 3)
    P0 = P.p[who[0]]
    arrived = np.hypot(*(R.world.truth(0)[:2] - B[:2])) < .6
    guest = np.hypot(*(P0 - B[:2])) < 3.2
    ok = bool(end) and end[0][2]["ok"] and arrived and guest
    return dict(ok=bool(ok), way=f"{a} to {b}", metres=round(float(length), 1), seconds=round(R.t, 1), guest_there=bool(guest), touched=len(W.touch),
                why="" if ok else r.safety.latched or ("guest not there" if arrived else "robot not there: " + "; ".join(x["text"] for x in T.alerts[-2:]))), R


# ---------- stopping: every hard test ----------
def _cruise(seed, people=1, yaw=0.0, at=(3.0, 5.0), vision=False):
    """A robot that really drives at cruise speed in the test hall."""
    R, T, S = make("test", robots=1, people=people, seed=seed, vision=vision)
    r = R.robots[0]
    for j in range(people):
        R.world.people.stand(j, (1.0, 9.3), 0)
    R.world._pose_people()                                      # move their legs there now, before the robot is put down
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
    elif "edge" in kind:
        if "under" in kind:                                        # the new sensor on the head is broken: the old ones must still work
            w.floor_ahead = lambda i: BEAM.copy()                  # it always says "flat floor"
        if kind == "edge not on the map":
            r.site = copy.copy(r.site)
            r.site.d = {**r.site.d, "pits": []}
        w.place(0, 13 + j * .5, 4.2, -np.pi / 2 + j * .2)
        r.loc.p[:] = w.truth(0)
        _straight(R, r, 9)
        edge = w.truth(0)[1] - 2.0
        ok = not W.fell and w.tilt(0) < 5 and w.speed(0) < .02 and edge > .1      # wheels stop at least 10 cm before the edge
        if kind == "stair edge, only the floor sensors under the bumper":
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
        _straight(R, r, 40, stop=lambda: r.safety.latched)        # it only creeps when its low sensor is broken
        _straight(R, r, 1)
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


HARD = ["child", "chair leg", "low box", "glass door", "stair edge", "edge not on the map", "stair edge, only the floor sensors under the bumper", "wet patch", "person in the way", "two groups", "lost Wi-Fi", "red button", "bumper", "lifted or tipped"]


# ---------- docking, billboard, delivery ----------
def docking(k):
    R, T, S = make("test", robots=1, people=0, seed=400 + k)
    rng = np.random.default_rng(k)
    r, w, b = R.robots[0], R.world, k % 7
    B = T.site.bays[b]
    p = [B[0] + rng.uniform(.8, 2.0), min(B[1] + rng.uniform(-.8, .8), 9.6), rng.uniform(-np.pi, np.pi)]      # not inside the wall at y = 10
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
        if any(e[1] == "unload" for e in T.events):
            r.job_info["gone"] = True
        if r.job_info.get("loaded") and r.job_name == "deliver" and w.module[0] == "tray" and "gone" not in r.job_info:
            d = np.hypot(*(w.d.qpos[w.free[item]:w.free[item] + 2] - w.truth(0)[:2]))
            if w.d.qpos[w.free[item] + 2] < .07 or d > .3:
                off.append(R.t)
    R.hooks.append(look)
    goal = T.jobs[0]["info"]["stop"]
    done = _end(R, T, "deliver", 220)
    near = np.hypot(*(w.truth(0)[:2] - T.site.stops[goal][:2])) < .5
    ok = done and near and not off
    return dict(ok=bool(ok), item=item, grams={"parcel": 100, "bottle": 200}[item], dropped=bool(off), max_tilt=round(W.tilt, 1), seconds=round(R.t, 1), why="" if ok else "dropped" if off else r.safety.latched or f"finished {done}, at the goal {bool(near)}"), R


# ---------- answers ----------
def answers(file="questions"):
    """Every test question once. Right = the right fact (or honestly 'I do not know')."""
    import time

    import yaml
    from common.site import ROOT
    from voice_app.brain import Brain
    from voice_app.meaning import load as load_meaning
    b, wrong, n, slow = Brain("event_host", load_meaning()), [], 0, 0.0
    for fact, qs in yaml.safe_load((ROOT / f"tests/{file}.yaml").read_text())["en"].items():
        for q in qs:
            t = time.time()
            a = b.answer(q)
            slow = max(slow, time.time() - t)
            n += 1
            if (a["fact"] or "unknown") != fact:
                wrong.append(f"{q} -> {a['fact'] or 'unknown'}")
    return dict(ok=n - len(wrong) >= .85 * n, model=b.meaning is not None, right=n - len(wrong), asked=n, slowest_s=round(slow, 3), wrong=wrong, why="; ".join(wrong)), None



def general():
    """Questions outside the facts file. General ones need a right answer; about the place, the day or the guest the robot must not invent anything."""
    import re
    import subprocess
    import time

    import yaml
    from common.site import ROOT
    from voice_app import chat
    from voice_app.brain import Brain
    from voice_app.meaning import load as load_meaning
    home, own = ROOT / "voice_app/model/chat", None
    if not chat.ready():
        if not (home / "qwen.gguf").is_file():
            return dict(ok=False, right=0, asked=0, invented=0, slowest_s=0, wrong=[1], why="The model is not installed. Run tools/get_model.sh chat"), None
        own = subprocess.Popen([home / "llama/llama-server", "-m", home / "qwen.gguf", "--port", "8002", "-c", "2048", "-np", "1", "-t", "4", "-cram", "0", "--no-repack", "--offline"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            if chat.ready():
                break
            time.sleep(.5)
    b, wrong, invented, slow = Brain("event_host", load_meaning()), [], 0, 0.0
    d = yaml.safe_load((ROOT / "tests/general.yaml").read_text())
    todo = [*d["general"].items(), *((q, None) for q in d["unknown"])]
    for q, want in todo:
        t = time.time()
        a = b.answer(q)
        text = chat.general(q, "10:15") if a.get("general") else None
        slow = max(slow, time.time() - t)
        said = text or a["text"]
        ok = bool(re.search(want, said.lower())) and (text or a["fact"] == "sum") if want else not text and a["kind"] != "answer"
        invented += want is None and text is not None
        if not ok:
            wrong.append(f"{q} -> {said}")
    if own:
        own.terminate()
    n = len(todo)
    return dict(ok=n - len(wrong) >= .8 * n and not invented, right=n - len(wrong), asked=n, invented=invented, slowest_s=round(slow, 2), wrong=wrong, why="; ".join(wrong)), None


# ---------- the team ----------
def _end(R, T, job, limit):
    """Run until no robot has this job. Returns True if it ended well."""
    res = []
    f = lambda: res.extend(d["ok"] for _, k, d in T.events if k == "done" and d["job"] == job)
    R.hooks.append(f)
    R.until(lambda: bool(res), limit)
    return bool(res) and res[0] is not False


def role_change(k):
    """Every role loads from its file only, answers, and knows its stops. Then one real job in its building."""
    role = list(Team.roles())[k]
    c = load("team")
    c["role"] = role
    R, T, S = make(load(f"roles/{role}")["site"], people=10, seed=700 + k, role=role, cfg=c, vision=True)
    fact = next(iter(T.role["facts"].values()))
    a = T.brain.answer(fact["q"][0])
    ok = a["text"] == fact["a"]["en"]
    stop = next(s for s in T.site.stops if s not in ("welcome",))
    T.do_goto(0, *map(float, T.site.stops[stop]))
    there = _end(R, T, "goto", 150)
    return dict(ok=bool(ok and there), role=role, seconds=round(R.t, 1), why="" if ok and there else f"answer {ok}, drove {there}"), R


def tour(k):
    role = ("campus_tour", "library")[k % 2]
    c = load("team")
    c["role"] = role
    R, T, S = make(load(f"roles/{role}")["site"], robots=2, people=8, seed=720 + k, role=role, cfg=c, vision=True)
    P = R.world.people
    W = T.site.stops["welcome"]
    P.stand(0, W[:2] + 1.2 * np.array([np.cos(W[2]), np.sin(W[2])]), W[2] + np.pi)
    said = []
    R.hooks.append(lambda: said.extend(d for _, k, d in T.events if k == "say"))
    T.do_tour()
    ok = _end(R, T, "tour", 420)
    silent = not any(d["sound"] for d in said)
    good = ok and (silent if role == "library" else not silent)
    return dict(ok=bool(good), role=role, stops=len(T.role["tour"]), silent=silent, seconds=round(R.t, 1), why="" if good else "; ".join(x["text"] for x in T.alerts[-2:]) or "sound setting"), R


def cover(k):
    """A robot with a guest halfway gets a low battery. Another one takes over and the guest still arrives."""
    R, T, S = make(robots=3, people=8, seed=740 + k, vision=True)
    P, A = R.world.people, T.site.stops["help_desk"]
    P.stand(0, A[:2] + 1.2 * np.array([np.cos(A[2]), np.sin(A[2])]), A[2] + np.pi)
    T.do_guide("exit_b", "help_desk")
    r = next(r for r in R.robots if r.job_name == "guide")
    R.until(lambda: "leg" in r.job_info and r.job_name == "guide", 60)
    R.until(lambda: False, 4)
    R.world.battery[r.i] = .19
    who = [0]                                                   # the person who really came along
    R.hooks.append(lambda: who.__setitem__(0, next(iter(S.guest.values()), who[0])))
    swap = R.until(lambda: any(q.job_name == "guide" for q in R.robots if q is not r), 60)
    ok = swap and _end(R, T, "guide", 120)
    guest = np.hypot(*(P.p[who[0]] - T.site.stops["exit_b"][:2])) < 3.2
    docked = R.until(lambda: R.world.contact(r.i), 90)
    return dict(ok=bool(ok and guest and docked), swapped=bool(swap), guest_there=bool(guest), guest=who[0], charged=bool(docked), seconds=round(R.t, 1), why="" if ok and guest and docked else str([x["text"] for x in T.alerts[-3:]])), R


def robot_lost(k):
    """The red button on one robot in the middle of a word: the others form it again."""
    R, T, S = make(people=6, seed=760 + k)
    T.do_spell("HELLO")
    R.until(lambda: T.word["ready"], 60)
    R.world.estop[k % 5] = True
    R.until(lambda: T.word and k % 5 not in T.word["robots"], 10)          # HELLO on four robots needs two parts of three letters
    ok = T.word and k % 5 not in T.word["robots"] and T.word["text"] == "HELLO" and R.until(lambda: T.word["ready"], 70)
    return dict(ok=bool(ok), parts=T.word["pages"] if T.word else 0, seconds=round(R.t, 1), why="" if ok else "not formed again"), R


def team_size(k):
    n = (1, 5, 7)[k % 3]
    R, T, S = make(robots=n, people=8, seed=780 + k)
    T.do_spell("WELCOME")
    a = R.until(lambda: T.word and T.word["ready"], 75)
    T.end_word()
    T.do_charge()
    b = R.until(lambda: all(R.world.contact(i) for i in range(n)), 150)
    return dict(ok=bool(a and b), robots=n, word_s=round(T.word_t, 1), all_back=bool(b), seconds=round(R.t, 1), why="" if a and b else f"word {a}, back in bays {b}"), R


def survey(k):
    R, T, S = make(robots=1, people=6, seed=800 + k)
    T.do_survey(("temperature", "air", "wifi")[k % 3])
    ok = _end(R, T, "survey", 400)
    p, rect = np.array(T.survey_data["points"]), T.site.d["survey"]["rect"]
    g = np.array([(x, y) for x in np.arange(rect[0], rect[2], .5) for y in np.arange(rect[1], rect[3], .5) if T.site_free((x, y))])
    seen = float(np.mean([np.hypot(*(p[:, :2] - q).T).min() < .7 for q in g])) if len(p) else 0
    return dict(ok=bool(ok and seen > .85), readings=len(p), floor_covered=round(seen, 2), seconds=round(R.t, 1), why="" if ok and seen > .85 else "part of the floor is missing"), R


def rounds(k):
    """Night rounds: a person and a blocked corridor must be reported near the right place."""
    R, T, S = make(robots=1, people=1, seed=820 + k, vision=True)
    S.cams.brightness = .28
    P = R.world.people
    who = np.array(T.grid.cell(T.site.stops["water"][:2] + [-.9, .6])) * T.grid.res
    P.stand(0, who, 0)
    S.trouble("block")
    c = T.site.d["rooms"]["corridor"]["rect"]
    bar = np.array([c[0] + (c[2] - c[0]) * .42, (c[1] + c[3]) / 2])
    T.do_rounds()
    done = _end(R, T, "rounds", 400)
    person = any(x["what"] == "person" and np.hypot(*(np.array(x["at"][:2]) - who)) < 1.0 for x in S.reports)
    block = any("block" in x["text"] and np.hypot(*(np.array(x["at"]) - bar)) < 3.5 for x in T.alerts if x["at"])
    pic = all(x["picture"] is not None for x in S.reports)
    return dict(ok=bool(person and block and pic), person_found=bool(person), barrier_reported=bool(block), round_done=bool(done), seconds=round(R.t, 1), why="" if person and block and pic else str([x["text"] for x in T.alerts])), R


def emergency(k):
    """All robots point to an open exit within 60 s and stand clear of the way out. Then one exit is blocked."""
    R, T, S = make(people=15, seed=840 + k, vision=False)
    R.until(lambda: False, 1)
    T.do_emergency(True)
    up = R.until(lambda: all("placed" in r.job_info for r in R.robots), 90)
    took = R.t

    def right():
        out = []
        for i, r in enumerate(R.robots):
            q = R.world.truth(i)
            d = T.exit_direction(q[:2])
            out.append(r.face["mode"] == "arrow" and abs((r.face["angle"] + q[2] - d + np.pi) % (2 * np.pi) - np.pi) < .5)
        return all(out)
    R.until(lambda: False, 6)                                     # arrows are refreshed every 5 s
    a = up and right()
    T.do_block_exit(T.site.d["exits"][k % 2])
    R.until(lambda: False, 11)
    b = up and right()
    ways = [T.grid.path(s, e) for s in T.site.stops.values() for e in T.open_exits()]
    ways = np.vstack([w for w in ways if w is not None])
    clear = min(np.hypot(*(ways - R.world.truth(i)[:2]).T).min() for i in range(R.world.n))
    ok = a and b and clear > .3
    return dict(ok=bool(ok), arrows_after_s=round(took, 1), arrows_right=bool(a), after_block=bool(b), clear_of_path_m=round(float(clear), 2), seconds=round(R.t, 1), why="" if ok else "see numbers"), R


def seeing(k):
    """Raised hand: the nearest free robot goes there. Queue: two robots go to the food court. Only camera pictures are used."""
    R, T, S = make(robots=3, people=9, seed=860 + k, vision=True)
    for r in R.robots:
        r.look = "slow"
    P = R.world.people
    if k % 2 == 0:
        T.do_host("welcome", 0)
        R.until(lambda: R.robots[0].face["mode"] == "ask", 60)
        T.auto = True
        x, y, a = R.world.truth(0)
        at = np.array(T.grid.cell((x + 2.4 * np.cos(a), y + 2.4 * np.sin(a)))) * T.grid.res
        P.set_active(1)
        P.p[0] = at
        P.yaw[0] = a + np.pi
        P.raise_hand(0, 60)
        ok = R.until(lambda: any(r.job_name == "help" and "reached" in r.job_info and np.hypot(*(R.world.truth(r.i)[:2] - P.p[0])) < 1.6 for r in R.robots), 60)
        return dict(ok=bool(ok), what="raised hand", seconds=round(R.t, 1), why="" if ok else "nobody came"), R
    T.do_host("food_court", 0)
    R.until(lambda: R.robots[0].face["mode"] == "ask", 90)
    P.make_queue(8)
    T.auto = True
    ok = R.until(lambda: sum(r.job_name == "attend" for r in R.robots) >= 2, 80)
    return dict(ok=bool(ok), what="queue", counted=T.crowd().get("food"), seconds=round(R.t, 1), why="" if ok else "queue not seen"), R


def lost(k):
    """A forgotten suitcase must be found and photographed. A standing person must not be reported as a thing."""
    R, T, S = make(robots=1, people=1, seed=900 + k, vision=True)
    route = T.site.d["rounds"]
    a, b = [T.site.stops[route[1 + k % 2 + j]][:2] for j in (0, 1)]
    way = T.grid.path(a, b)
    q = way[len(way) // 2]
    bag = np.array(T.grid.cell(q + np.random.default_rng(k).uniform(-.5, .5, 2))) * T.grid.res
    R.world.set_prop("bag", *bag, 30 * k)
    who = np.array(T.grid.cell(T.site.stops[route[0]][:2] + [-.8, .6])) * T.grid.res
    R.world.people.stand(0, who, 0)
    T.do_lost()
    _end(R, T, "lost", 400)
    L = [np.array(x["at"][:2]) for x in S.reports if x["lost"]]
    found = [np.hypot(*(p - bag)) < .4 for p in L]
    wrong = len(L) - sum(found)
    ok = any(found) and not wrong
    return dict(ok=bool(ok), found=bool(any(found)), wrong_reports=wrong, seconds=round(R.t, 1), why="" if ok else f"bag at {bag.round(1)}, reports {[p.round(1).tolist() for p in L]}"), R


def find(k):
    """Someone asks for a lost suitcase in words. A robot must find it with its camera; a cardboard box is there to confuse it."""
    R, T, S = make(robots=1, people=3, seed=940 + k, vision=True)
    route = T.site.d["rounds"]
    rng = np.random.default_rng(k)
    way = T.grid.path(T.site.stops[route[k % 3]][:2], T.site.stops[route[k % 3 + 1]][:2])
    free = lambda q: np.array(T.grid.cell(q + rng.uniform(-.5, .5, 2))) * T.grid.res
    bag, box = free(way[len(way) // 2]), free(way[len(way) // 5])
    R.world.set_prop("bag", *bag, 50 * k)
    if np.hypot(*(bag - box)) > 1.2:
        R.world.set_prop("box_b", *box, 20)
    said = T.do_ask(["Please find my blue suitcase", "I lost my suitcase", "Hey UNISON, can you look for a blue suitcase?"][k % 3], 0)
    _end(R, T, "find", 500)
    L = [np.array(x["at"][:2]) for x in S.reports if x["lost"]]
    ok = bool(L) and np.hypot(*(L[0] - bag)) < .6
    return dict(ok=bool(ok), answer=said, off_m=round(float(np.hypot(*(L[0] - bag))), 2) if L else None, seconds=round(R.t, 1), why="" if ok else f"bag at {bag.round(1)}, said {[p.round(1).tolist() for p in L]}"), R


LANDMARKS = {"red door": "door", "green plant": "plant", "trash bin": "bin", "bench": "bench", "round table": "table", "white column": "column"}


def directions(plan, k):
    """A robot follows spoken directions to things it must recognise with its camera. plan False: it has no floor plan either."""
    text, start = [("Go to the green plant", "lab"), ("Go past the bench and stop at the white column", "help_desk"), ("Please drive to the trash bin", "water"), ("Go to the bench", "welcome"), ("Go past the white column, then go to the round table", "welcome"),
                   ("Turn around and go to the green plant", "help_desk"), ("Go to the trash bin", "first_aid"), ("Walk to the round table and wait", "water"), ("Hey UNISON, go to the red door", "welcome")][k % 9]
    R, T, S = make(robots=1, people=8, seed=1200 + k, vision=True)
    r, w = R.robots[0], R.world
    s = T.site.stops[start]
    w.place(0, *s)
    r.loc.p[:], r.docked = s, False
    W = Watch(R)
    if not plan:
        r.forget_plan(True)
        R.until(lambda: False, 1.5)
    n = len(T.events)
    said = T.do_ask(text, 0)
    ok = _end(R, T, "walk", 420)
    goal = LANDMARKS[next(v for v in LANDMARKS if text.lower().replace(" and wait", "").endswith(v))]
    near = min(np.hypot(*(np.array(f["at"][:2]) - w.truth(0)[:2])) for f in T.site.d["furniture"] if f["kind"] == goal)
    good = bool(ok and near < 2.0 and not W.touch and r.safety.latched is None)
    return dict(ok=good, order=text, answer=said, from_it_m=round(float(near), 2), own_position_off_m=round(float(np.hypot(*(w.truth(0)[:2] - r.p[:2]))), 2), drove_m=round(r.travelled, 1), seconds=round(R.t, 1),
                why="" if good else r.safety.latched or ("touched a person" if W.touch else "; ".join(x["text"] for x in T.alerts[-2:]) or f"{near:.1f} m away")), R


def spoken(k):
    """A guest says where they want to go. The nearest person comes, and the robot brings them there."""
    text, goal = [("Take me to the auditorium please", "auditorium"), ("Can you guide me to the toilet?", "washrooms"), ("I want to go to the food court", "food_court"), ("Hey UNISON, show me the way to the water", "water")][k % 4]
    R, T, S = make(robots=2, people=12, seed=960 + k, vision=True)
    said = T.do_ask(text, 0)
    who = [0]
    R.hooks.append(lambda: who.__setitem__(0, next(iter(S.guest.values()), who[0])))
    ok = _end(R, T, "guide", 260)
    guest = np.hypot(*(R.world.people.p[who[0]] - T.site.stops[goal][:2])) < 3.2
    return dict(ok=bool(ok and guest), answer=said, guest_there=bool(guest), seconds=round(R.t, 1), why="" if ok and guest else "; ".join(x["text"] for x in T.alerts[-2:]) or "not there"), R


def autopilot(k):
    """Nobody gives a job for a while. The robots must man their posts, keep one robot free, and search for lost things by themselves."""
    R, T, S = make(people=12, seed=980 + k, vision=True)
    T.auto = T.autopilot = True
    T.clock, T.clock_rate = (10 * 3600, 6) if k % 2 == 0 else (21 * 3600, 6)
    jobs, free, n = set(), 0, 0

    def look():
        jobs.update(r.job_name for r in R.robots)
    R.hooks.append(look)
    R.until(lambda: False, 170)
    want = {"host", "lost"} if k % 2 == 0 else {"rounds"}
    posts = [s for s in T.role["posts"] if any(np.hypot(*(R.world.truth(i)[:2] - T.site.stops[s][:2])) < .5 for i in range(5))]
    spare = len(T.free())
    ok = want <= jobs and (len(posts) >= 2 or k % 2) and spare >= 1
    return dict(ok=bool(ok), jobs=sorted(jobs), posts=posts, free=spare, seconds=round(R.t, 1), why="" if ok else "see numbers"), R


def speaker(k):
    """Someone calls from any side, 1 to 3 m away. The robot must face them within 15 degrees."""
    R, T, S = make("test", robots=1, people=0, seed=920 + k)
    rng = np.random.default_rng(k)
    r, w = R.robots[0], R.world
    w.place(0, 6, 5, rng.uniform(-np.pi, np.pi))
    r.loc.p[:] = w.truth(0)
    r.docked = False
    b, d = rng.uniform(-np.pi, np.pi), rng.uniform(1, 3)
    w.voice = (6 + d * np.cos(b), 5 + d * np.sin(b), 9)
    T.auto = True                                                # the robot hears it by itself, nobody gives it a job
    done = R.until(lambda: "heard" in r.job_info or any(e[1] == "done" and e[2]["job"] == "listen" for e in T.events), 15)
    x, y, a = w.truth(0)
    off = abs(np.degrees((np.arctan2(w.voice[1] - y, w.voice[0] - x) - a + np.pi) % (2 * np.pi) - np.pi))
    return dict(ok=bool(done and off < 15), degrees_off=round(float(off), 1), seconds=round(R.t, 1), why="" if done and off < 15 else "wrong direction"), R


def modules(k):
    """Every clip-on module can be put on, and the robot still drives with it."""
    kind = ("tray", "sign", "survey")[k % 3]
    R, T, S = make("test", robots=1, people=0, seed=880 + k)
    R.world.set_module(0, kind)
    T.do_goto(0, 6, 5, 0)
    ok = _end(R, T, "goto", 60) and np.hypot(*(R.world.truth(0)[:2] - [6, 5])) < .3
    return dict(ok=bool(ok), module=kind, why="" if ok else "did not arrive"), R


def full_day(k, hours=6):
    """A long day of mixed work with real battery use. ff speeds the battery up, so that a day fits into a test; charging speeds up the same way."""
    ff = 12
    R, T, S = make(people=8, seed=900 + k, battery__fast_forward=ff)
    T.auto = True
    rng, low, n, rescue, down, W = np.random.default_rng(k), 0, 0, 0, set(), Watch(R)
    end, next_job = hours * 3600 / ff, 5
    stops = [s for s in T.site.stops if s not in ("welcome",)]
    while R.t < end:
        R.tick()
        if R.t > next_job:
            next_job = R.t + rng.uniform(15, 40)
            what = rng.integers(3)
            if what == 0:
                T.do_host(str(rng.choice(stops)))
            elif what == 1 and T.free():
                s = T.site.stops[str(rng.choice(stops))]
                T.do_goto(T.pick(s[:2]).i, *map(float, s))
            elif what == 2:
                T.do_rounds()
            T.waiting = T.waiting[:2]
        if R.world.k % 50 == 0:
            n += 1
            low += T.on_duty() < 4
            for r in R.robots:
                if (r.safety.latched or r.sen["battery"] < .02) and r.i not in down:
                    down.add(r.i)
                    rescue += 1
                elif r.i in down and R.world.k % 1500 == 0:              # after up to half a minute a person comes (this was counted above)
                    S.rescue(r.i)
                    if r.safety.latched:
                        T.do_release(r.i)
                    elif r.sen["battery"] < .02 and not r.sen["charging"]:
                        R.world.place(r.i, *R.world.dock_pose(r.i))      # carries the empty robot to its bay
                elif r.i in down and not r.safety.latched and r.sen["battery"] > .02:
                    down.discard(r.i)
    ok = rescue <= 1 and low / n < .05
    return dict(ok=bool(ok), hours=hours, four_on_duty=round(1 - low / n, 3), rescues=rescue, touched=len(W.touch), km=round(sum(r.travelled for r in R.robots) / 1000, 2),
                batteries=[round(r.sen["battery"], 2) for r in R.robots], why="" if ok else "; ".join(x["text"] for x in T.alerts[-4:])), R


def soak(k):
    """30 minutes in real battery time with cameras, people and random jobs: nothing may crash."""
    R, T, S = make(people=20, seed=950 + k, vision=True)
    T.auto, S.live = True, False
    rng, t = np.random.default_rng(k), 0
    stops = list(T.site.stops)
    while R.t < 1800:
        R.tick()
        if R.t > t:
            t = R.t + 30
            what = int(rng.integers(6))
            [lambda: T.do_spell("HELLO"), lambda: T.do_host(str(rng.choice(stops))), T.do_rounds, lambda: T.do_announce("The next session starts soon."), T.do_queue, T.do_charge][what]()
            for r in R.robots:
                if r.safety.latched:
                    T.do_release(r.i)
    return dict(ok=True, minutes=30, distance_m=round(sum(r.travelled for r in R.robots)), alerts=len(T.alerts), why=""), R


def day_show(k):
    """The show for the professor, played without a window. Every scene must do what its caption says."""
    from types import SimpleNamespace
    from team.day import Day
    c = load("team")
    R = Run("event", 5, 40, c["seed"] + k, c)
    T = Team(R, "event_host")
    S = Stage(R, T, vision=True)
    d = Day(SimpleNamespace(team=T, stage=S, run=R))
    seen, scenes, done, words, W = "", [], [], [], Watch(R)
    R.hooks.append(lambda: done.extend((d["job"], d["ok"]) for _, x, d in T.events if x == "done"))
    while d.play is not None and R.t < 900:
        R.tick()
        d.step()
        if T.word and T.word["ready"] and T.word["text"] not in words:
            words.append(T.word["text"])
        if d.title != seen:
            seen = d.title
            scenes.append((round(R.t), seen))
    swapped = any("covers for" in a["text"] for a in T.alerts)
    good = {"HELLO": "HELLO" in words, "guided": ("guide", True) in done, "billboard": ("billboard", True) in done, "cover": swapped, "goodbye": "BYE" in words,
            "all charging": all(R.world.contact(i) for i in range(5)), "nobody touched": not W.touch}
    return dict(ok=all(good.values()), minutes=round(R.t / 60, 1), scenes=scenes, why="missing: " + ", ".join(a for a, b in good.items() if not b) + " | " + "; ".join(a["text"] for a in T.alerts[-8:]) if not all(good.values()) else ""), R
