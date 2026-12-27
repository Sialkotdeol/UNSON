"""The robot's own map of a place it has no floor plan for. Drawn from the LiDAR while it drives.
It looks like a Site to the rest of the robot code, so finding the position and planning work the same way."""
import numpy as np
from scipy.ndimage import binary_dilation, distance_transform_edt

from common.grid import Grid


class Sketch:
    res, nres, reach = .05, .1, 6.0

    def __init__(self, size):
        self.d, self.stops = {"pits": [], "rounds": []}, {}
        n = 2 * (np.ceil(np.asarray(size) / self.nres).astype(int) + 1)       # paper size only: nothing is drawn yet
        self.odds = np.zeros(n, np.float32)                                  # below 0 = free, above 0 = something is there
        self.edges = set()                                                   # where the floor ends: never forgotten
        self.k = 0
        self.refresh()

    def add(self, p, ranges, low=(), drops=()):
        """One LiDAR turn from pose p. low: things the LiDAR cannot see. drops: where the floor ends."""
        self.edges |= {tuple(c) for c in np.round(np.reshape(drops, (-1, 2)) / self.nres).astype(int)}
        a = p[2] + np.arange(len(ranges)) * 2 * np.pi / len(ranges)
        o = p[:2] - .03 * np.array([np.cos(p[2]), np.sin(p[2])])
        way = np.c_[np.cos(a), np.sin(a)]
        s = np.arange(.05, self.reach, self.res)
        k = (s < ranges[:, None] - .08) & (ranges[:, None] > 0)
        free, hit = np.zeros(self.odds.shape, bool), np.zeros(self.odds.shape, bool)
        free[self._cells((o + way[:, None] * s[:, None])[k])] = True
        c = np.arange(-6, 7) * self.res
        free[self._cells(np.stack(np.meshgrid(p[0] + c, p[1] + c), -1).reshape(-1, 2))] = True      # where the robot stands
        j = (ranges > 0) & (ranges < self.reach)
        hit[self._cells(o + way[j] * ranges[j, None])] = True
        self.odds[free & ~hit] -= .35
        self.odds[hit] += .9
        np.clip(self.odds, -3, 4, out=self.odds)
        self.k += 1
        if self.k % 5 == 1:
            self.refresh(low)

    def _cells(self, q):
        c = np.round(q / self.res).astype(int)
        c = c[((c >= 0) & (c < self.odds.shape)).all(1)]
        return c[:, 0], c[:, 1]

    def refresh(self, low=()):
        wall = self.odds > .8
        self.scan_dist = distance_transform_edt(~wall) * self.res if wall.any() else np.full(wall.shape, 9.0)
        block = lambda m: m.reshape(m.shape[0] // 2, 2, -1, 2).any((1, 3))
        solid, free = block(wall), block(self.odds < -.6)
        for q in low:
            c = np.round(np.asarray(q) / self.nres).astype(int)
            if ((c >= 0) & (c < solid.shape)).all():
                solid[tuple(c)] = True
        for x, y in self.edges:                                             # and a little around it: a stair is wide
            solid[max(x - 2, 0):x + 3, max(y - 2, 0):y + 3] = True
        solid[0, :] = solid[-1, :] = solid[:, 0] = solid[:, -1] = True
        self.known = free | solid
        self.solid, self.clear = solid, distance_transform_edt(~solid) * self.nres
        self.grid = Grid(solid, self.clear, self.nres)
        self.grid.set_blocked(~self.known)                                  # only drive where it has looked
        self.edge = self.grid.free & binary_dilation(~self.known)           # here the unknown begins

    def room_at(self, p):
        return None
