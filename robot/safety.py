"""The safety controller. It sits between every movement command and the wheels, runs 50 times a second,
and always wins. It uses only this robot's own sensors."""
import numpy as np

from common.site import FLOOR, NEAR, NEAR_MAX, rot

FRONT, REAR, HALF = .098, .101, .153          # robot outline from the wheel centre
HARD_BRAKE = .95                              # m/s2. The robot nods onto its nose at about 1.1
BEAM = np.hypot(np.hypot(*(FLOOR - [.037, 0]).T), .300)       # beam lengths of the floor-ahead sensor on a flat floor
STOP_REASONS = ("red button", "bumper", "edge", "tipped or lifted")


class Safety:
    def __init__(self, cfg):
        self.c, self.s = cfg["speed"], cfg["safety"]
        self.v = self.w = 0.0
        self.latched = None                   # a stop that only the operator can release
        self.reason = ""
        self.cmd, self.cmd_t = (0.0, 0.0), -9.0
        self.link_ok_since = 0.0
        self.link_lost = False
        self.close = False                    # slow precise mode for docking and the billboard stand
        self.down = np.array([0, 0, 9.81])
        self.scan_xy = np.zeros((0, 2))
        self.moved = np.zeros(3)              # own movement since the last scan
        self.pose = np.zeros(3)               # own movement since the start, to remember where a drop was
        self.drops, self.deep = [], np.zeros(3, int)
        self.gap = 9.0
        self.pressed_t = -9.0
        self.high = 0
        self.recover = 0.0
        self.hard = 2.0 if cfg.get("design", {}).get("front_glides") else HARD_BRAKE
        self.tipped = 0
        self.narrow = False                   # squeezing into a line of robots: only look straight ahead
        self.cap = 9.0                        # lower top speed near stairs that are on the floor plan
        self.gentle = False                   # softer starts and stops while carrying something

    def new_scan(self, xy):
        self.scan_xy, self.moved = xy, np.zeros(3)

    def command(self, v, w, t):
        self.cmd, self.cmd_t = (float(v), float(w)), t

    def release(self):
        """The operator allows driving again."""
        if self.latched:
            self.latched, self.recover = None, 2.5      # back away slowly for a moment, never forward

    def _points(self, near):
        """Scan points and close-range points in the robot frame, corrected for our own movement."""
        c, s = np.cos(self.moved[2]), np.sin(self.moved[2])
        p = (self.scan_xy - self.moved[:2]) @ np.array([[c, -s], [s, c]])
        k = near < NEAR_MAX - .01
        q = np.c_[FRONT + near[k] * np.cos(NEAR[k]), near[k] * np.sin(NEAR[k])]
        return np.vstack([p, q, self.drop_points()])

    def drop_points(self):
        """Places where the floor ends, in the robot frame. They count as obstacles."""
        return (np.array(self.drops).reshape(-1, 2) - self.pose[:2]) @ rot(self.pose[2])

    def _look_down(self, floor):
        """The floor is much further away than it should be: stairs ahead."""
        deeper = floor - BEAM
        self.deep = np.where(deeper > .12, self.deep + 1, 0)
        at = FLOOR @ rot(self.pose[2]).T + self.pose[:2]
        for k in range(3):
            if self.deep[k] > 1 and all(np.hypot(*(d - at[k])) > .03 for d in self.drops):
                self.drops.append(at[k])
            elif abs(deeper[k]) < .03:                 # there is floor here after all
                self.drops = [d for d in self.drops if np.hypot(*(d - at[k])) > .06]
        self.drops = [d for d in self.drops if np.hypot(*(d - self.pose[:2])) < 2]

    def update(self, sen, t, dt):
        """Returns the safe speed (v, w). Call it on every control step."""
        S, C = self.s, self.c
        # 1. stops that need the operator
        self.down += (sen["accel"] - self.down) * .08
        tilt = np.degrees(np.arccos(np.clip(self.down[2] / max(np.linalg.norm(self.down), 1e-3), -1, 1)))
        front_edge = sen["cliff"][:2].max() > .05
        rear_edge = sen["cliff"][2] > .05
        self.high = self.high + 1 if sen["cliff"].min() > .035 else 0
        self.tipped = self.tipped + 1 if tilt > S["tilt_deg"] else 0
        if sen["estop"]:
            self.latched = "red button"
        elif self.latched:
            pass                                      # keep the first reason
        elif sen["bumper"].any() and not self.close and not self.recover:
            self.latched, self.pressed_t = "bumper", t
        elif self.tipped > 4 or self.high > 5:
            self.latched = "tipped or lifted"
        elif (front_edge and self.v >= -.01 and self.cmd[0] >= 0 and not self.recover) or (rear_edge and self.v < 0):
            self.latched = "edge"
        # 2. lost commands: stop, and start again only when the link has been stable for a while
        if t - self.cmd_t > S["command_timeout"]:
            self.link_lost, self.link_ok_since = True, None
        elif self.link_lost:
            self.link_ok_since = self.link_ok_since or t
            if t - self.link_ok_since > S["link_stable"]:
                self.link_lost = False

        v, w = self.cmd
        self.recover = max(0, self.recover - dt)
        if self.recover:
            v, w = -.10, 0.0
        self.reason, brake = "", .5                    # normal slowing is soft: braking hard while turning makes the robot nod
        if self.latched or self.link_lost:
            v = w = 0.0
            self.reason = self.latched or "no commands"
            brake = self.hard
        v = np.clip(v, -.15, min(C["limit"], self.cap, .25 if self.gentle else 9))              # slow when reversing: low things behind are not seen
        w = np.clip(w, -C["turn"], C["turn"])
        # 3. things in the way
        self._look_down(sen["floor"])
        P = self._points(sen["near"])
        self.gap = 9.0
        if len(P):
            sign = 1 if v >= 0 else -1
            edge = FRONT if sign > 0 else REAR
            ahead = P[:, 0] * sign - edge
            side = np.abs(P[:, 1])
            path = (ahead > -.05) & (side < HALF + (-.02 if self.narrow else .015 if self.close else .05))
            wide = (ahead > -.02) & (side < HALF + (-.02 if self.narrow else .13))
            self.gap = float(max(ahead[path].min(), 0)) if path.any() else 9.0
            loose = float(max(ahead[wide].min(), 0)) if wide.any() else 9.0
            stop = .012 if self.close else S["stop"]
            if self.close:
                v = np.clip(v, -.10, .10)
            if self.gap <= stop and v != 0:
                v, brake, self.reason = 0.0, self.hard, self.reason or "something in the way"
            elif not self.close and v != 0:
                room = max(self.gap - stop - .02, 0)
                top = np.sqrt(2 * C["brake"] * room)
                if min(self.gap, loose) < S["slow"]:
                    top = min(top, .12 + .33 * max(min(self.gap, loose) - .2, 0) / .4)
                    self.reason = self.reason or "careful"
                if top < abs(v):
                    brake = max(brake, C["brake"])
                v = sign * min(abs(v), top)
        # 4. smooth speed changes
        up, dn = C["accel"] * dt, brake * dt
        if self.gentle:                               # a load on the front tray leaves little balance: soft always, and slow
            up, dn = .2 * dt, .3 * dt
        dv = v - self.v
        slowing = abs(v) < abs(self.v) or v * self.v < 0
        self.v += np.clip(dv, -dn if slowing or dv < 0 and self.v > 0 else -up, dn if slowing else up)
        self.w += np.clip(w - self.w, -(1.5 if self.gentle else 4.5) * dt, (1.5 if self.gentle else 4.5) * dt)
        if self.latched:
            self.w = 0.0
        return self.v, self.w

    def odometry(self, dx, dy, da):
        c, s = np.cos(self.moved[2]), np.sin(self.moved[2])
        self.moved += [c * dx - s * dy, s * dx + c * dy, da]
        self.pose[:2] += rot(self.pose[2]) @ [dx, dy]
        self.pose[2] += da
