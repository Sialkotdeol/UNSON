"""Follow directions in words, also where there is no floor plan: "go past the bench and stop at the green plant".
The object finder says what is in the picture. Where to look next, and every movement, is decided by normal code."""
import numpy as np
from scipy.ndimage import label

from team.finder import SURE

wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi


def mark_seen(r, seen, p, reach=4.0):
    """The part of the map that the camera saw from pose p (up to the first wall)."""
    g = r.grid
    a = p[2] + np.radians(np.linspace(-60, 60, 90))
    s = np.arange(0, reach, g.res * .7)
    c = np.round((p[:2] + np.c_[np.cos(a), np.sin(a)][:, None] * s[:, None]) / g.res).astype(int)
    ok = ((c >= 0) & (c < g.shape)).all(-1)
    c = np.clip(c, 0, np.array(g.shape) - 1)
    ok = np.logical_and.accumulate(ok & (g.clear[c[..., 0], c[..., 1]] > 0), axis=1)
    seen[c[..., 0][ok], c[..., 1][ok]] = True


def next_look(r, seen, heading=None):
    """The best place to look from next: close, large, and in the direction that was asked for."""
    g = r.grid
    todo = g.free & ~seen
    if r.sketch:
        todo |= r.sketch.edge
    cost = g.field(r.p[:2])[0].reshape(g.shape)
    parts, n = label(todo & np.isfinite(cost), np.ones((3, 3)))
    best, out = 1e9, None
    for k in range(1, n + 1):
        c = np.argwhere(parts == k)
        if len(c) < 8:
            continue
        w = cost[tuple(c.T)]
        q = c[np.argmin(np.where(w < .8, w + 3, w))] * g.res
        score = cost[tuple(np.round(q / g.res).astype(int))] - .01 * min(len(c), 250)
        if heading is not None:
            score += 2.5 * (1 - np.cos(np.arctan2(*(c.mean(0) * g.res - r.p[:2])[::-1]) - heading))
        if score < best:
            best, out = score, (q, c.mean(0) * g.res, c)
    return out


def fresh_look(r, limit=9):
    """Wait for a picture that was taken after now."""
    t0, end = r.t, r.t + limit
    while r.t < end:
        if r.sought is not None and r.sought["t"] > t0 + .3:
            return r.sought
        yield
    return None


def confirm(r, q, near=1.5):
    """It may be at q: go closer and look a second time. Returns its place or None."""
    d = q - r.p[:2]
    if np.hypot(*d) > near + .3:
        yield from r.goto(q - d / np.hypot(*d) * near, speed=.35, tol=.25, patience=21)
    yield from r.turn_to(np.arctan2(*(q - r.p[:2])[::-1]), tol=.08, limit=4)
    yield from r.wait(.4)
    b = yield from fresh_look(r)
    return np.array(b["xy"]) if b and b["score"] > SURE and abs(b["bearing"]) < .6 else None


def look_for(r, thing, heading=None, limit=300):
    """Search until the thing is seen twice. Returns its place, or None when everything was looked at."""
    r.seeking, r.sought, r.all_things = thing, None, True
    seen, wrong, used, end = np.zeros(r.grid.shape, bool), [], None, r.t + limit
    go = target = None
    try:
        yield from fresh_look(r)
        while r.t < end:
            a = r.sought
            if a is not None and a is not used:
                used = a
                q = np.array(a["xy"])
                if a["score"] > SURE and np.hypot(*(q - r.p[:2])) < 6 and all(np.hypot(*(q - o)) > .8 for o in wrong):
                    at = yield from confirm(r, q)
                    if at is not None:
                        return at
                    wrong.append(q)
                    go = None
                mark_seen(r, seen, np.array(a["from"]))
                if target is not None and seen[tuple(target[2].T)].mean() > .7 and not (r.sketch and r.sketch.edge[tuple(target[2].T)].mean() > .3):
                    go = None                                      # already seen on the way
            if go is None:
                target = next_look(r, seen, heading)
                if target is None:
                    return None
                go = r.goto(target[0], speed=.4, tol=.3, patience=14)
            try:
                next(go)
            except StopIteration:
                yield from r.turn_to(np.arctan2(*(target[1] - r.p[:2])[::-1]), tol=.15, limit=3)
                b = yield from fresh_look(r, 6)
                if b is None or b["score"] < SURE:
                    seen[tuple(target[2][np.hypot(*(target[2] * r.grid.res - r.p[:2]).T) < 1.5].T)] = True       # done here, whatever it looked like
                go = None
            yield
        return None
    finally:
        r.seeking, r.all_things = None, False


def walk(r, team, steps):
    """steps: list of (how, what). how is "to", "past", "left", "right" or "back"."""
    heading, said = None, []
    if r.docked:
        yield from r.undock()
    for n, (how, what) in enumerate(steps):
        last = n == len(steps) - 1
        r.light, r.face = "green", {"mode": "caption", "text": f"{how} {what}".strip().capitalize()}
        if how in ("left", "right", "back"):
            heading = wrap(r.p[2] + {"left": np.pi / 2, "right": -np.pi / 2, "back": np.pi}[how])
            yield from r.turn_to(heading, tol=.1, limit=5)
            continue
        if what in team.site.stops and not r.sketch:                   # a named place on the floor plan
            at = team.site.stops[what][:2]
            if (yield from r.goto(at, tol=.3)) is False:
                r.tell("alert", text=f"{r.name} cannot reach: {what}")
                return False
        else:
            at = yield from look_for(r, what, heading)
            if at is None:
                r.tell("alert", text=f"{r.name} looked around and did not find: {what}")
                r.say(f"I am sorry, I cannot find the {what}.")
                return False
            d = at - r.p[:2]
            stop = 1.0
            if last and np.hypot(*d) > stop + .2:
                yield from r.goto(at - d / np.hypot(*d) * stop, speed=.35, tol=.2, patience=14)
            if last:
                yield from r.turn_to(np.arctan2(*(at - r.p[:2])[::-1]), tol=.1, limit=4)
            r.tell("landmark", what=what, at=at.tolist())
        d = at - r.p[:2]
        heading = float(np.arctan2(d[1], d[0]))
        said.append(what)
    r.face = {"mode": "caption", "text": "Here we are"}
    r.say(f"Here we are: the {said[-1].replace('_', ' ')}." if said else "Done.", key="arrived")
    return True
