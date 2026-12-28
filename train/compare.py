"""Fair comparison: normal code, trained AI alone, and both together, in the full simulation, on the same 100 situations nobody trained on."""
import gc
import os

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[v] = "1"
import numpy as np

from team import jobs
from tests import scenarios as S
from train.policy import load_policy

FIRST = 5000                                  # these seeds are used nowhere else


def crowd(k):
    R, T, St = S.make("test", robots=1, people=12, seed=FIRST + k)
    g, w, r, P = np.random.default_rng(FIRST + k), R.world, R.robots[0], R.world.people
    y, goal = g.uniform(3.5, 7), np.array([12.0, g.uniform(3.5, 7)])
    w.place(0, 1.8, y, 0)
    r.loc.p[:] = [1.8, y, 0]
    r.docked = False
    for i in range(12):
        P.p[i] = g.uniform([3.5, 2.8], [12, 8])
        P.state[i] = dict(do="walk", goal=g.uniform([1.5, 2.8], [13, 8]), until=P.t + 99)
    W = S.Watch(R)

    def go():
        ok = yield from r.goto(goal, tol=.25)
        return ok
    r.start("goto", go())
    return R, r, W, lambda: (np.hypot(*(w.truth(0)[:2] - goal)) < .5 and not W.touch and not r.safety.latched, {}), 80


def dock(k, forwards=False):
    """Both start a little wrong: up to 6 cm to the side and 11 degrees off."""
    R, T, St = S.make("test", robots=1, people=0, seed=FIRST + k)
    g, w, r = np.random.default_rng(FIRST + k), R.world, R.robots[0]
    F = T.site.stands["hall_b"] if forwards else T.site.bays[k % 5]
    a, x, y = F[2], g.uniform(.65, .85), g.uniform(-.06, .06)
    p = [F[0] + x * np.cos(a) - y * np.sin(a), F[1] + x * np.sin(a) + y * np.cos(a), a + (np.pi if forwards else 0) + g.uniform(-.2, .2)]
    w.place(0, *p)
    r.loc.p[:] = p
    r.docked = False
    err = []

    def go():
        from common.site import BAY, STAND
        e = yield from (r.align(F, STAND, .144, False, speed=.07, settle=1.5) if forwards else r.align(F, BAY, .124, True, done=lambda: r.sen["charging"]))
        for _ in range(100 if not forwards else 0):          # the same last push for both
            r.want = (-.03 if not r.sen["charging"] else 0, 0)
            r.safety.close = True
            yield
        err.append(e)
    r.start("dock", go())

    def score():
        q = w.truth(0)
        side = abs(-np.sin(a) * (q[0] - F[0]) + np.cos(a) * (q[1] - F[1])) * 1000
        turn = abs(np.degrees((q[2] - p[2] + np.pi) % (2 * np.pi) - np.pi + (p[2] - a - (np.pi if forwards else 0))))
        return (side < 6 and turn < 2.5 if forwards else w.contact(0)), dict(side_mm=side, angle=turn)
    return R, r, None, score, 60


def lead(k):
    R, T, St = S.make("test", robots=1, people=1, seed=FIRST + k, vision=True)
    g, w, r, P = np.random.default_rng(FIRST + k), R.world, R.robots[0], R.world.people
    y, goal = g.uniform(3.5, 7), np.array([12.0, g.uniform(3.5, 7), 0])
    w.place(0, 3, y, 0)
    r.loc.p[:] = [3, y, 0]
    r.docked, r.guest, r.guest_t = False, np.array([1.8, y]), 0.0
    P.guest(0, 0, at=(1.8, y), loses_interest=g.choice([0, .15, .3]))
    P.pace[0] = g.uniform(.4, 1.3)
    St.guest[0] = 0
    gaps = []
    r.start("guide", jobs.lead(r, T, goal))
    R.hooks.append(lambda: gaps.append(np.hypot(*(P.p[0] - w.truth(0)[:2]))))
    return R, r, None, lambda: (np.hypot(*(w.truth(0)[:2] - goal[:2])) < .5 and gaps[-1] < 3.2, dict(gap_m=np.mean(gaps), too_far=np.mean(np.array(gaps) > 2.2))), 120


SKILLS = {"crowd": crowd, "dock": dock, "stand": lambda k: dock(k, True), "lead": lead}


def one(a):
    skill, k, ai = a                                      # ai: "", "alone" or "together"
    gc.collect()                                           # clear away the last simulation, or memory fills up
    R, r, W, score, limit = SKILLS[skill](k)
    r.policies.clear()
    if ai:
        r.policies[skill] = load_policy(skill)
        r.policies[skill].alone = ai == "alone"
    R.until(lambda: r.job is None or r.safety.latched, limit)
    ok, extra = score()
    touched = len(W.touch) if W else 0
    if ai:
        extra["ai_used"] = r.policies[skill].used / max(r.policies[skill].n, 1)
    return dict(ok=bool(ok), seconds=R.t, touched=touched, **extra)


def table(rows):
    keys = [k for k in rows[0] if k not in ("ok", "touched")]
    return dict(success=sum(r["ok"] for r in rows), touched=sum(r["touched"] > 0 for r in rows), **{k: round(float(np.mean([r[k] for r in rows if r["ok"]] or [np.nan])), 3) for k in keys})
