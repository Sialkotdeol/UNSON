"""Choosing wheel movement: try many short arcs, throw away the ones that hit something, keep the best."""
import numpy as np

RADIUS = .165
V = np.array([0, .1, .2, .3, .4, .5])
W = np.linspace(-1.5, 1.5, 17)
T = np.linspace(.2, 2.2, 11)


def arcs(v, w):
    """End points of arcs (n, times, xy) in the robot frame."""
    a = w[:, None] * T
    r = np.where(np.abs(w) < 1e-3, 0, v / np.where(np.abs(w) < 1e-3, 1, w))[:, None]
    x = np.where(np.abs(w[:, None]) < 1e-3, v[:, None] * T, r * np.sin(a))
    y = np.where(np.abs(w[:, None]) < 1e-3, 0, r * (1 - np.cos(a)))
    return np.stack([x, y], -1), a


def choose(target, speed, obstacles, mates, last_w=0.0, idea=None, trust=0.0):
    """target: point to steer at (robot frame). obstacles: (n, 2) points. mates: (m, 5) x, y, vx, vy, gap.
    idea: (v, w) from the trained AI. It is measured like every other arc and used if it is clear and at most `trust` worse than our own best.
    Returns v, w, the clearance of the chosen arc and whether it was the idea."""
    scale = speed / V[-1]
    vv, ww = [g.ravel() for g in np.meshgrid(V * scale, W, indexing="ij")]
    if idea is not None:
        vv, ww = np.append(vv, idea[0]), np.append(ww, idea[1])
    P, heading = arcs(vv, ww)
    clear = np.full(len(vv), 1.0)
    now = 1.0                                         # clearance where we stand
    if len(obstacles):
        o = obstacles[np.hypot(*obstacles.T) < 1.6]
        if len(o) > 140:
            o = o[np.argsort(np.hypot(*o.T))[:140]]
        if len(o):
            d = np.sqrt(((P[:, :, None] - o) ** 2).sum(-1)).min(-1)          # arcs x times
            clear = np.minimum(clear, (d - RADIUS).min(1))
            now = np.hypot(*o.T).min() - RADIUS
    for x, y, vx, vy, gap in mates:
        q = np.array([x, y]) + T[:, None] * np.array([vx, vy])
        d = np.sqrt(((P - q) ** 2).sum(-1)) - gap
        clear = np.minimum(clear, d.min(1) + .02)
        now = min(now, np.hypot(x, y) - gap + .02)
    far = np.sqrt(((P - target) ** 2).sum(-1))         # how close each arc comes to the target
    j, n = far.argmin(1), np.arange(len(vv))
    a, to, dist = heading[n, j], target - P[n, j], far[n, j]
    face = np.abs((np.arctan2(to[:, 1], to[:, 0]) - a + np.pi) % (2 * np.pi) - np.pi)
    cost = 2.2 * dist + .45 * face * (dist > .1) + .6 * np.clip(.32 - clear, 0, 1) * 4 + .05 * np.abs(ww - last_w) - .15 * vv
    cost[(clear < min(.06, now - .005)) & (vv > 0)] = 1e6
    if idea is not None:
        cost[-1] = cost[-1] - trust if cost[-1] < 1e6 else 1e6        # also refuses an answer that is not a number
    k = int(np.argmin(cost))
    return float(vv[k]), float(ww[k]), float(clear[k]), idea is not None and k == len(vv) - 1
