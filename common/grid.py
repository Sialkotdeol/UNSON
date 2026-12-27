"""Shortest paths on the floor plan. Costs go up near walls, so paths keep to the middle."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra


class Grid:
    def __init__(self, solid, clear, res, radius=0.19, soft=0.55):
        self.res, self.shape, self.clear = res, solid.shape, clear
        self.radius, self.soft = radius, soft
        self.cache = {}
        self.set_blocked(np.zeros_like(solid))

    def set_blocked(self, extra):
        """extra: cells the robots have found blocked, on top of the plan."""
        self.extra = extra
        self.cache.clear()
        nx, ny = self.shape
        free = (self.clear > self.radius) & ~extra
        cost = 1 + 4 * np.clip(1 - self.clear / self.soft, 0, 1) ** 2
        idx = np.arange(nx * ny).reshape(nx, ny)
        I, J, W = [], [], []
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            a = (slice(0, nx - dx), slice(max(0, -dy), ny - max(0, dy)))
            b = (slice(dx, nx), slice(max(0, dy), ny + min(0, dy)))
            ok = free[a] & free[b]
            w = (cost[a] + cost[b]) / 2 * np.hypot(dx, dy) * self.res
            I += [idx[a][ok], idx[b][ok]]
            J += [idx[b][ok], idx[a][ok]]
            W += [w[ok], w[ok]]
        self.free = free
        self.graph = coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), shape=(nx * ny,) * 2).tocsr()

    def cell(self, p):
        c = np.clip(np.round(np.asarray(p[:2]) / self.res).astype(int), 0, np.array(self.shape) - 1)
        if self.free[tuple(c)]:
            return tuple(c)
        r = 8                                       # nearest free cell close by
        x0, y0 = max(c[0] - r, 0), max(c[1] - r, 0)
        sub = np.argwhere(self.free[x0:c[0] + r + 1, y0:c[1] + r + 1])
        if len(sub) == 0:
            return tuple(c)
        sub += (x0, y0)
        return tuple(sub[np.argmin(((sub - c) ** 2).sum(1))])

    def field(self, goal):
        """Cost to reach goal from everywhere, and the next cell on the way."""
        g = self.cell(goal)
        if g not in self.cache:
            if len(self.cache) > 60:
                self.cache.pop(next(iter(self.cache)))
            d, prev = dijkstra(self.graph, indices=int(np.ravel_multi_index(g, self.shape)), return_predecessors=True)
            self.cache[g] = d.astype(np.float32), prev
        return self.cache[g]

    def cost(self, a, goal):
        return float(self.field(goal)[0][np.ravel_multi_index(self.cell(a), self.shape)])

    def path(self, start, goal):
        """List of points from start to goal, or None if there is no way."""
        d, prev = self.field(goal)
        i = int(np.ravel_multi_index(self.cell(start), self.shape))
        if not np.isfinite(d[i]):
            return None
        pts = []
        while i >= 0 and len(pts) < 2000:
            pts.append(np.unravel_index(i, self.shape))
            i = int(prev[i])
        p = np.array(pts, float) * self.res
        if len(p) > 4:                              # smooth the corners
            q = np.pad(p, ((2, 2), (0, 0)), mode="edge")
            p[1:-1] = ((q[:-4] + q[1:-3] + q[2:-2] + q[3:-1] + q[4:]) / 5)[1:-1]
        p[-1] = goal[:2] if self.free[self.cell(goal)] and np.hypot(*(p[-1] - goal[:2])) < .2 else p[-1]
        return p
