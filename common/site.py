"""The building plan: loaded from config/sites/*.yaml and turned into shapes and grid maps.

Robots are allowed to know the plan (like a real floor plan). They never see people or added objects here.
"""
from pathlib import Path

import numpy as np
import yaml
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parent.parent
SCAN_Z = 0.34


def load(name):
    return yaml.safe_load((ROOT / f"config/{name}.yaml").read_text())


def rot(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s], [s, c]])


def furniture_shapes(f):
    """Simple solid shapes: (type, centre xyz, size, colour). Boxes use half sizes, cylinders (radius, half height)."""
    w, d = (np.array(f.get("size", [1, 1])) / 2).tolist()
    k = f["kind"]
    wood, white, dark = "#B98B5E", "#ECE8DF", "#30383B"
    return {
        "desk":    lambda: [("box", (0, 0, .37), (w, d, .37), white), ("box", (0, 0, .755), (w + .03, d + .03, .015), wood)],
        "counter": lambda: [("box", (0, 0, .5), (w, d, .5), wood), ("box", (0, 0, 1.02), (w + .04, d + .04, .02), dark)],
        "table":   lambda: [("cylinder", (0, 0, .015), (.24, .015), dark), ("cylinder", (0, 0, .52), (.035, .5), dark),
                            ("cylinder", (0, 0, 1.04), (.36, .018), wood)],
        "column":  lambda: [("cylinder", (0, 0, 1.5), (.2, 1.5), white)],
        "bench":   lambda: [("box", (0, 0, .43), (w, d, .025), wood), ("box", (-w + .12, 0, .2), (.03, d - .03, .2), dark),
                            ("box", (w - .12, 0, .2), (.03, d - .03, .2), dark)],
        "plant":   lambda: [("cylinder", (0, 0, .2), (.19, .2), "#D9D3C5"), ("cylinder", (0, 0, .8), (.26, .4), "#3F7D4E")],
        "bin":     lambda: [("cylinder", (0, 0, .33), (.16, .33), "#1F7A7A")],
        "door":    lambda: [("box", (0, 0, 1.025), (w, d, 1.025), "#B3261E")],
        "water":   lambda: [("box", (0, 0, .5), (.17, .2, .5), "#C9D3D6")],
        "printer": lambda: [("box", (0, 0, .5), (.3, .3, .5), "#D8DBDB")],
        "shelf":   lambda: [("box", (0, 0, .95), (w, d, .95), wood)],
        "stage":   lambda: [("box", (0, 0, .2), (w, d, .2), dark)],
        "bed":     lambda: [("box", (0, 0, .35), (w, d, .25), "#DDE7EA")],
    }[k]()


class Site:
    def __init__(self, name):
        self.name = name
        self.d = load(f"sites/{name}")
        self.size = np.array(self.d["size"], float)
        self.stops = {k: np.array([v[0], v[1], np.radians(v[2])]) for k, v in self.d["stops"].items()}
        b = self.d["bays"]
        self.bays = [np.array([b["start"][0] + i * b["step"][0], b["start"][1] + i * b["step"][1], np.radians(b["facing"])])
                     for i in range(b["count"])]
        self.stands = {k: np.array([v[0], v[1], np.radians(v[2])]) for k, v in self.d["stands"].items()}
        self._grids()

    def solids(self):
        """Every fixed thing as (type, xy, yaw, z range, half size or radius, glass?)."""
        out = []
        for w in self.d["walls"]:
            a, b = np.array(w[:2], float), np.array(w[2:4], float)
            v = b - a
            out.append(("box", (a + b) / 2, np.arctan2(v[1], v[0]), (0, 3), (np.linalg.norm(v) / 2 + .06, .06), len(w) > 4))
        for f in self.d["furniture"]:
            x, y, yaw = f["at"]
            for t, c, s, _ in furniture_shapes(f):
                p = np.array([x, y]) + rot(np.radians(yaw)) @ np.array(c[:2])
                h = s[2] if t == "box" else s[1]
                out.append((t, p, np.radians(yaw), (c[2] - h, c[2] + h), s[:2] if t == "box" else s[0], False))
        for px, py, a in self.bays:          # the two posts and back plate of each charging bay
            out += self._fixture(px, py, a, BAY)
        for px, py, a in self.stands.values():
            out += self._fixture(px, py, a, STAND)
        return out

    @staticmethod
    def _fixture(px, py, a, spec):
        R = rot(a)
        out = [("cylinder", np.array([px, py]) + R @ np.array([spec["post_x"], s * spec["post_y"]]), a, (0, .42), spec["post_r"], False)
               for s in (1, -1)]
        out.append(("box", np.array([px, py]) + R @ np.array([spec["plate_x"], 0]), a, (0, .2), (.02, spec["post_y"]), False))
        return out

    def _raster(self, res, pick, grow=0.0):
        n = np.ceil(self.size / res).astype(int) + 1
        X, Y = np.meshgrid(np.arange(n[0]) * res, np.arange(n[1]) * res, indexing="ij")
        g = np.zeros(n, bool)
        for t, p, yaw, z, s, glass in self.solids():
            if not pick(z, glass):
                continue
            dx, dy = X - p[0], Y - p[1]
            if t == "box":
                c, q = np.cos(yaw), np.sin(yaw)
                g |= (np.abs(c * dx + q * dy) <= s[0] + grow) & (np.abs(-q * dx + c * dy) <= s[1] + grow)
            else:
                g |= dx * dx + dy * dy <= (s + grow) ** 2
        return g, X, Y

    def _grids(self):
        # what the LiDAR should see: distance to the nearest visible surface
        self.res = 0.03
        seen, _, _ = self._raster(self.res, lambda z, glass: z[0] < SCAN_Z < z[1] and not glass)
        # signed: positive in front of a surface, negative inside the wall, so a match is not biased
        self.scan_dist = (distance_transform_edt(~seen) - distance_transform_edt(seen)) * self.res
        # where a robot may drive
        self.nres = 0.1
        solid, X, Y = self._raster(self.nres, lambda z, glass: z[0] < .42, .03)
        for x0, y0, x1, y1 in self.d["pits"]:
            solid |= (X > x0 - .15) & (X < x1 + .15) & (Y > y0 - .15) & (Y < y1 + .15)
        solid[0, :] = solid[-1, :] = solid[:, 0] = solid[:, -1] = True
        self.solid = solid
        self.clear = distance_transform_edt(~solid) * self.nres

    def room_at(self, p):
        for k, r in self.d["rooms"].items():
            x0, y0, x1, y1 = r["rect"]
            if x0 <= p[0] < x1 and y0 <= p[1] < y1:
                return k
        return None


# Charging bay and billboard stand, in their own frame: x points out towards the robot.
# Tall posts are there so the LiDAR (0.34 m up) can line up with them.
NEAR, NEAR_MAX = np.radians(np.linspace(-75, 75, 31)), 2.0      # low front sensor: directions and range (m)
FLOOR = np.array([[.48, 0], [.46, .15], [.46, -.15]])            # floor-ahead sensor: where its three beams meet the floor
BAY = {"post_x": .06, "post_y": .215, "post_r": .025, "plate_x": 0.0}
STAND = {"post_x": 0.0, "post_y": .215, "post_r": .02, "plate_x": -.05}
