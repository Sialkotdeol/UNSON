"""One robot. It gets sensor readings and jobs, and gives wheel speeds, arm angles, a face, a light and speech.

Jobs are written as Python generators: each `yield` means "wait for the next control step" (20 ms).
"""
import numpy as np

from common.site import BAY, NEAR, STAND, rot, NEAR_MAX
from robot import drive
from robot.localise import Localiser
from robot.safety import FRONT, Safety
from robot.sketch import Sketch

wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi


FOLD = np.array([.3, -1.0, .3, -1.0])          # arms folded against the body: the robot turns inside the width of its wheels


def lift_pose(u, a_extra=0.0):
    """Arm angles for hook height u (mm). Formula from the 3D design."""
    a, b = 49.8 - .2 * u + .0065 * u * u + a_extra, 79.7 + .8 * u - .0036 * u * u
    one = np.radians([-a, a - b + 95])
    return np.r_[one, one]


class Robot:
    def __init__(self, i, name, site, grid, cfg, start):
        self.i, self.name, self.site, self.grid, self.cfg = i, name, site, grid, cfg
        self.loc = Localiser(site, start)
        self.safety = Safety(cfg)
        self.want = (0.0, 0.0)
        self.arms = FOLD.copy()
        self.scan = np.zeros((0, 2))          # last scan, robot frame at that time
        self.scan_pose = self.loc.p.copy()
        self.scan_n = 0
        self.stairs = np.array([(x, y) for x0, y0, x1, y1 in site.d["pits"] for x in np.arange(x0, x1 + .01, .1) for y in (y0, y1)]
                               + [(x, y) for x0, y0, x1, y1 in site.d["pits"] for y in np.arange(y0, y1 + .01, .1) for x in (x0, x1)], float).reshape(-1, 2)   # edges on the floor plan
        self.sketch = None                    # own map, when it works without a floor plan
        self.low = {}                         # low or glass things the front sensor found: cell -> (first, last time seen)
        self.mates = {}                       # what team mates say over the radio
        self.path = np.zeros((0, 2))
        self.goal = None
        self.t = 0.0
        self.sen = None
        self.job, self.job_name, self.job_info = None, "idle", {}
        self.face = {"mode": "eyes"}
        self.caption, self.caption_t = "", -99.0
        self.light = "green"
        self.out = []                         # messages to the team: (kind, data)
        self.docked = True
        self.in_line = None                   # (metres, place): drive straight ahead before leaving a word line
        self.link = True
        self.module = None
        self.quiet = False
        self.seen = []                        # people the camera found: dict(xy, hand, score)
        self.seen_t = -99.0
        self.stuck_t = 0.0
        self.manual = None                    # (v, w, time) from the operator or from ROS
        self.policies = {}                    # trained AI, if switched on
        self.guest = None
        self.guest_v = np.zeros(2)            # how the guest moves
        self.guest_look = None                # colours of the guest's clothes, only during the trip
        self.sought = None                    # last answer of the object finder
        self.cam_low, self.cam_low_t = np.zeros((0, 2)), -99.0      # low things the camera sees when the low sensor is broken
        self.ears = None                      # function that gives a short piece of sound from both microphones
        self.travelled = 0.0
        self.odom = np.zeros(3)               # wheels and gyro only, never corrected by the map

    def forget_plan(self, on):
        """on: put the floor plan away and draw an own map from here. off: use the floor plan again."""
        if on == bool(self.sketch):
            return
        if on:
            self.plan = self.site, self.grid, self.stairs
            self.sketch = self.site = Sketch(self.site.size)
            self.grid, self.stairs = self.sketch.grid, np.zeros((0, 2))
        else:
            self.site, self.grid, self.stairs = self.plan
            self.sketch = None
        self.loc.use(self.site)

    # ---------- called by the simulator / real robot driver ----------
    def new_scan(self, r):
        a = np.arange(len(r)) * 2 * np.pi / len(r)
        k = r > 0
        self.ranges = r
        xy = np.c_[r[k] * np.cos(a[k]) - .030, r[k] * np.sin(a[k])]        # the LiDAR sits 30 mm behind the centre
        self.scan = xy
        self.safety.new_scan(xy)
        self.loc.correct(xy)
        self.scan_pose = self.loc.p.copy()
        self.scan_n += 1
        if self.sketch and abs(self.loc.w) < 1.0:                  # draw the new place, but not from a blurred scan
            n = self.sketch.grid
            self.sketch.add(self.scan_pose, r, self.low_points(), self.safety.drop_points() @ rot(self.p[2]).T + self.p[:2])
            if self.sketch.grid is not n:
                self.loc.use(self.sketch)
                self.grid = self.sketch.grid

    def step(self, sen, t, dt):
        """One control step. Returns wheel speeds (rad/s) and arm angles."""
        self.sen, self.t = sen, t
        move = self.loc.predict(sen["enc"], sen["gyro"][2], dt)
        self.safety.odometry(*move)
        self.travelled += abs(move[0])
        self.odom[:2] += rot(self.odom[2]) @ np.array(move[:2])
        self.odom[2] = wrap(self.odom[2] + move[2])
        broken = not sen.get("near_ok", True)
        if broken:
            sen = self.sen = dict(sen, near=self._near_from_camera())
        self._remember_low(sen["near"])
        self.safety.cap = (.20 if t - self.cam_low_t < 1.5 else .10) if broken else .30 if any(x0 - 1 < self.p[0] < x1 + 1 and y0 - 1 < self.p[1] < y1 + 1 for x0, y0, x1, y1 in self.site.d["pits"]) else 9.0
        self.want = (0.0, 0.0)
        if self.manual and t - self.manual[2] < .3:
            self.want = self.manual[:2]
        elif self.job is not None:
            try:
                next(self.job)
            except StopIteration as e:
                self.finish(e.value if e.value is not None else True)
        if self.link:
            self.safety.command(*self.want, t)
        v, w = self.safety.update(sen, t, dt)
        k = 1 / self.loc.R
        return (v - w * self.loc.L / 2) * k, (v + w * self.loc.L / 2) * k, self.arms

    def camera_near(self, near, pose):
        """Distances that the depth model guessed from a picture taken at this pose."""
        k = near < NEAR_MAX
        self.cam_low = np.c_[FRONT + near[k] * np.cos(NEAR[k]), near[k] * np.sin(NEAR[k])] @ rot(pose[2]).T + pose[:2]
        self.cam_low_t = self.t

    def _near_from_camera(self):
        """The low sensor is broken: the last camera guess, moved along with the robot."""
        out = np.full(len(NEAR), NEAR_MAX)
        if len(self.cam_low):
            q = self.to_robot(self.cam_low) - [FRONT, 0]
            b, r = np.arctan2(q[:, 1], q[:, 0]), np.maximum(np.hypot(*q.T), .01)
            n = np.round((b / NEAR[-1] + 1) * (len(NEAR) - 1) / 2).astype(int)
            k = (n >= 0) & (n < len(NEAR))
            np.minimum.at(out, n[k], r[k])
        return out

    def _remember_low(self, near):
        if self.safety.close:
            return
        a = NEAR
        k = near < .9
        if self.low:                                               # forget what is gone: old, or we now look past it
            c = np.array(list(self.low))
            q = self.to_robot(c * .05) - [FRONT, 0]
            r, b = np.hypot(*q.T), np.arctan2(q[:, 1], q[:, 0])
            past = (np.abs(b) < 1.25) & (r < near[np.clip(np.round((b / a[-1] + 1) * (len(a) - 1) / 2).astype(int), 0, len(a) - 1)] - .12)
            for z, gone in zip(map(tuple, c), past):
                if gone or self.t - self.low[z][1] > 12:
                    del self.low[z]
        if k.any():
            q = np.c_[FRONT + near[k] * np.cos(a[k]), near[k] * np.sin(a[k])]
            # keep only what the LiDAR does not see itself: low boxes and glass, not people or team mates
            if len(self.scan):
                q = q[np.sqrt(((q[:, None] - self.scan) ** 2).sum(-1)).min(1) > .28]
            q = q @ rot(self.loc.p[2]).T + self.loc.p[:2]
            for m in self.mates.values():
                q = q[np.hypot(*(q - m["p"][:2]).T) > .35]
            for z in map(tuple, np.round(q / .05).astype(int)):
                self.low[z] = (self.low.get(z, (self.t,))[0], self.t)

    def low_points(self):
        """Low things that stayed in place for half a second (so not feet)."""
        z = [c for c, (a, b) in self.low.items() if b - a > .5]
        drops = self.safety.drop_points() @ rot(self.p[2]).T + self.p[:2]          # stairs that are not on the floor plan
        return np.vstack([np.array(z, float).reshape(-1, 2) * .05, drops])

    # ---------- jobs ----------
    def start(self, name, gen, **info):
        self.stop_job()
        self.job, self.job_name, self.job_info = gen, name, info

    def stop_job(self):
        if self.job is not None:
            self.job.close()
        self.job, self.job_name, self.job_info = None, "idle", {}
        self.path, self.goal = np.zeros((0, 2)), None
        self.safety.close = self.safety.narrow = self.safety.gentle = False
        self.light = "green"

    def finish(self, ok):
        name, info = self.job_name, self.job_info
        self.job = None
        self.stop_job()
        self.tell("done", job=name, ok=ok, info=info)

    def tell(self, kind, **data):
        self.out.append((kind, data))

    def say(self, text, lang="en", key=None):
        """Speak and show a caption. In quiet mode only the caption is shown."""
        self.caption, self.caption_t = text, self.t
        self.tell("say", text=text, lang=lang, sound=not self.quiet, key=key)

    # ---------- helpers ----------
    @property
    def p(self):
        return self.loc.p

    def to_robot(self, pts):
        return (np.atleast_2d(pts) - self.p[:2]) @ rot(self.p[2])

    def scan_world(self):
        return self.scan @ rot(self.scan_pose[2]).T + self.scan_pose[:2]

    def strangers(self, gap=.18):
        """Scan points that are not on the floor plan: people, team mates and new things."""
        w = self.scan_world()
        if not len(w):
            return w
        c = (w / self.site.res).round().astype(int)
        k = (c >= 0).all(1) & (c < self.site.scan_dist.shape).all(1)
        w, c = w[k], c[k]
        w = w[self.site.scan_dist[c[:, 0], c[:, 1]] > gap]
        for m in self.mates.values():
            if len(w):
                w = w[np.hypot(*(w - m["p"][:2]).T) > .16]
        return w

    def clusters(self, gap=.18, join=.38):
        """Group stranger points into leg pairs / objects. Returns (n, 2) centres in the world frame."""
        w = self.strangers(gap)
        out = []
        while len(w):
            near = np.hypot(*(w - w[0]).T) < join
            if near.sum() >= 2:
                out.append(w[near].mean(0))
            w = w[~near]
        return np.array(out).reshape(-1, 2)

    def wait(self, seconds):
        end = self.t + seconds
        while self.t < end:
            yield

    def turn_to(self, yaw, tol=.03, limit=8):
        end = self.t + limit
        ok = 0
        while self.t < end and ok < 5:
            e = wrap(yaw - self.p[2])
            ok = ok + 1 if abs(e) < tol else 0
            self.want = (0.0, 0.0 if abs(e) < tol * .6 else float(np.clip(2.6 * e, -1.5, 1.5) + np.sign(e) * .06))
            yield

    def leave_line(self):
        """Come straight out of a line of robots before turning. Neighbours go different distances, so that nobody bumps."""
        (far, slot), self.in_line = self.in_line, None
        x0, end, side = self.p[:2].copy(), self.t + 5, np.array([-np.sin(slot[2]), np.cos(slot[2])])
        if far < .5:                                               # every second robot waits until its neighbours have gone
            yield from self.wait(2.2)
            end += 2.2
        while np.hypot(*(self.p[:2] - x0)) < far and self.t < end:
            aim = slot[2] - np.clip(4 * (side @ (self.p[:2] - slot[:2])), -.4, .4)
            self.want = (.4, float(np.clip(3 * wrap(aim - self.p[2]), -.8, .8)))
            yield

    def undock(self):
        if self.in_line is not None:
            yield from self.leave_line()
        if not self.docked:
            return
        self.docked = False
        self.tell("undocked")
        x0 = self.p[:2].copy()
        end = self.t + 12
        h = self.p[2]
        while np.hypot(*(self.p[:2] - x0)) < .34 and self.t < end:
            self.want = (.3, float(np.clip(2 * wrap(h - self.p[2]), -.5, .5)))
            yield

    def goto(self, goal, speed=None, tol=.12, yaw=None, patience=60, keep=None):
        """Drive to a place. keep: optional function called each step, returning a speed factor 0..1."""
        yield from self.undock()
        cruise = speed or self.cfg["speed"]["cruise"]
        goal = np.array(goal, float)
        self.goal = goal
        last_plan, best, best_t, k = -9, 1e9, self.t, 0
        held = 0
        self.safety.close = False
        v = w = 0.0
        while True:
            left = np.hypot(*(goal[:2] - self.p[:2]))
            if left < tol:
                break
            f = keep() if keep else 1.0
            if self.t - last_plan > 1.0:
                path = self.grid.path(self.p, goal)
                last_plan = self.t
                if path is None:
                    self.path = np.zeros((0, 2))
                    self.goal = None
                    return False
                self.path = path
                cost = self.grid.cost(self.p, goal)
                if cost < best - .15 or f < .3 or self.safety.latched or self.safety.link_lost:
                    best, best_t = min(cost, best) if f >= .3 else cost, self.t
                elif self.t - best_t > 7:
                    best_t, best = self.t, cost + .3
                    if self._report_block():
                        last_plan = -9
                    elif self.t - self.stuck_t > 4:
                        self.stuck_t = self.t
                        yield from self._wriggle()
                    patience -= 7
                    if patience <= 0:
                        self.tell("stuck", at=self.p.copy())
                        self.goal = None
                        return False
            k += 1
            if k % 5 == 1:                                        # choose a new arc 10 times a second
                d = np.hypot(*(self.path - self.p[:2]).T)
                j = int(np.argmin(d))
                ahead = .5 + 1.2 * abs(self.loc.v)
                while j < len(self.path) - 1 and np.hypot(*(self.path[j] - self.p[:2])) < ahead:
                    j += 1
                target = self.to_robot(self.path[j] if j < len(self.path) - 1 or left > .3 else goal[:2])[0]
                top = min(cruise, np.sqrt(2 * .5 * max(left - tol * .5, .01)) + .05) * f
                near = self.sen["near"]                            # feet and other low things right now
                near = np.c_[FRONT + near * np.cos(NEAR), near * np.sin(NEAR)][near < .9]
                obs = np.vstack([self._without_mates(self.scan), self._without_mates(near, .25)])
                L = np.vstack([self.low_points(), self.stairs])
                if len(L):
                    obs = np.vstack([obs, self.to_robot(L)])
                blocked = self.safety.gap < self.cfg["safety"]["stop"] + .04 and f > 0 and left > .35
                held = held + 1 if blocked else 0
                if held > 3:                                      # held up: step around it
                    held = 0
                    yield from self._side_step(target, obs)
                    continue
                ai = self.policies.get("crowd") if f > 0 and left > .6 else None
                idea = ai.idea(self.ranges, target, left, self.loc.v, self.loc.w, top) if ai else None
                v, w, _, took = drive.choose(target, max(top, .02), obs, self._mates(goal), w, idea, ai.trust if ai else 0)
                if ai:                                            # both work side by side, the arc check picks one
                    v, w = ai.pick(idea, took, (v, w))
                ang = np.arctan2(target[1], target[0])
                if abs(ang) > 1.0:                                # far off: turn first
                    v, w = 0.0, float(np.clip(2.2 * ang, -1.5, 1.5))
                if f == 0:
                    v = w = 0.0
            self.want = (v, w)
            yield
        self.goal, self.path = None, np.zeros((0, 2))
        if yaw is not None:
            yield from self.turn_to(yaw)
        return True

    def _without_mates(self, pts, r=.16):
        for m in self.mates.values():
            if len(pts):
                pts = pts[np.hypot(*(pts - self.to_robot(m["p"][:2])[0]).T) > r]
        return pts

    def _mates(self, goal):
        out = []
        c, s = np.cos(self.p[2]), np.sin(self.p[2])
        for m in self.mates.values():
            d = m["p"][:2] - self.p[:2]
            if np.hypot(*d) > 2.2:
                continue
            x, y = c * d[0] + s * d[1], -s * d[0] + c * d[1]
            vx, vy = m["v"] * np.cos(m["p"][2] - self.p[2]), m["v"] * np.sin(m["p"][2] - self.p[2])
            gap = (.32 if m["v"] < .03 else .375) + (0 if self.job_name == "spell" else .03)     # folded arms turn within .31; tighter only when lining up
            if m["rank"] < self.i and m["v"] > .03:               # give way to lower numbers
                gap += .06
            out.append((x, y, vx, vy, gap))
        return out

    def _report_block(self):
        """Something new stands on the path and does not move: tell the team, so everyone plans around it."""
        near = self.strangers(.22)
        near = np.vstack([near.reshape(-1, 2), self.low_points()])
        if not len(near) or not len(self.path):
            return False
        near = near[np.hypot(*(near - self.p[:2]).T) < 2.0]
        if not len(near):
            return False
        d = np.sqrt(((near[:, None] - self.path[None, :60]) ** 2).sum(-1)).min(1)
        if (d < .3).any():
            self.tell("blocked", points=near, at=self.p.copy())
            return True
        return False

    def _side_step(self, target, obs):
        """Turn to the free direction closest to where we want to go, and drive half a metre that way."""
        want = np.arctan2(target[1], target[0])
        for m in self.mates.values():
            obs = np.vstack([obs, self.to_robot(m["p"][:2])])
        best, turn = 9.0, None
        for a in np.radians(np.arange(-150, 151, 15)):
            q = obs @ rot(a)
            way = q[(q[:, 0] > 0) & (np.abs(q[:, 1]) < .24)]
            room = way[:, 0].min() if len(way) else 3.0
            c = abs(wrap(a - want)) + .2 * abs(a)
            if room > .85 and c < best:
                best, turn = c, a
        if turn is None:
            yield from self._wriggle()
            return
        yield from self.turn_to(wrap(self.p[2] + turn), tol=.05, limit=3)
        x0, end = self.p[:2].copy(), self.t + 3
        while np.hypot(*(self.p[:2] - x0)) < .45 and self.t < end and self.safety.gap > .32:
            self.want = (.3, 0.0)
            yield

    def _wriggle(self):
        """Back up a little and turn, when boxed in."""
        end = self.t + 1.6
        while self.t < end:
            self.want = (-.12, .25)
            yield

    # ---------- precise driving to a fixture with two posts ----------
    def _posts(self, fix, spec, guess):
        """Measure the fixture in the robot frame from the two posts. guess: pose of the fixture (x, y, yaw), robot frame."""
        R = rot(guess[2])
        got = []
        for s in (1, -1):
            c = guess[:2] + R @ np.array([spec["post_x"], s * spec["post_y"]])
            q = self.scan[np.hypot(*(self.scan - c).T) < .10] if len(self.scan) else self.scan
            if len(q) < 2:
                return None
            ray = q.mean(0) - [-.03, 0]
            got.append(q.mean(0) + ray / np.hypot(*ray) * spec["post_r"] * .78)     # surface to centre
        a, b = got
        if abs(np.hypot(*(a - b)) - 2 * spec["post_y"]) > .05:
            return None
        d = a - b
        yaw = np.arctan2(-d[0], d[1])
        mid = (a + b) / 2 - rot(yaw) @ np.array([spec["post_x"], 0])
        return np.array([*mid, yaw])

    def align(self, fixture, spec, stop_at, backwards, speed=.08, settle=1.0, done=None):
        """Line up with a bay (backwards) or a stand (forwards) and stop with our centre stop_at metres in front of it.
        Returns the final sideways error in metres, or None if the posts were not found."""
        self.safety.close = True
        est, n, k_seen, lost = None, 0, self.scan_n, self.t
        begin = self.t
        policy = self.policies.get("dock" if backwards else "stand")
        while self.t - begin < 45:
            # carry the estimate along with our own movement
            v, w = self.loc.v, self.loc.w
            if est is not None:
                da = w * .02
                est[:2] = rot(-da) @ (est[:2] - [v * .02, 0])
                est[2] = wrap(est[2] - da)
            if self.scan_n != k_seen:
                k_seen = self.scan_n
                g = est
                if g is None:
                    g = np.array([*self.to_robot(fixture[:2])[0], wrap(fixture[2] - self.p[2])])
                m = self._posts(fixture, spec, g)
                if m is not None:
                    n += 1
                    a = max(.12, 1 / n)
                    est = m if est is None else est + a * np.array([m[0] - est[0], m[1] - est[1], wrap(m[2] - est[2])])
                    lost = self.t
            if est is None or self.t - lost > 1.2:
                if self.t - lost > 3:
                    self.safety.close = False
                    return None
                yield
                continue
            # our pose in the fixture frame: x out from the fixture, y sideways
            q = -(rot(est[2]).T @ est[:2])
            th = -est[2]
            if not backwards:                                  # look along the driving direction instead
                q, th = np.array([-q[0], -q[1]]), wrap(th - np.pi)
            x_left = (q[0] - stop_at) if backwards else (-stop_at - q[0])
            if self.t - begin < settle:
                self.want = (0.0, 0.0)
                yield
                continue
            x_left += .0046                                    # measured once: we always stopped this much too early
            if x_left <= .001 or (done and done()):
                break
            sgn = -1 if backwards else 1
            vv = min(speed, .012 + x_left * .9)
            aim = np.clip(-4.5 * q[1] * sgn, -.40, .40) if x_left > .025 else 0.0
            ww = float(np.clip(2.6 * wrap(aim - th), -.7, .7))
            if policy:                                         # the trained AI steers while it agrees with our own sum
                vv, ww = policy(x_left, q[1], wrap(th), v, w, speed, (vv, ww))
            self.want = (sgn * vv, ww)
            yield
        self.want = (0.0, 0.0)
        for _ in range(10):
            yield
        self.safety.close = False
        return None if est is None else float(q[1])

    def dock(self, bay):
        """Reverse into a charging bay until both contacts touch. Tries four times."""
        B = self.site.bays[bay]
        out = np.array([np.cos(B[2]), np.sin(B[2])])
        self.light = "amber"
        for attempt in range(4):
            if not (yield from self.goto(B[:2] + out * .80, tol=.05, yaw=B[2])):
                return False
            yield from self.align(B, BAY, .124, True, done=lambda: self.sen["charging"])
            self.safety.close = True
            end = self.t + 2.0
            while not self.sen["charging"] and self.t < end:       # last centimetre: push gently until the contacts touch
                self.want = (-.03, 0.0)
                yield
            self.want = (0.0, 0.0)
            for _ in range(15):
                yield
            self.safety.close = False
            if self.sen["charging"]:
                self.docked, self.light = True, "blue"
                self.loc.p[:] = [*(B[:2] + out * .127), B[2]]      # a bay is a known place: reset the position
                self.tell("docked", tries=attempt + 1)
                return True
            self.docked = True
            self.tell("dock_retry")
            yield from self.undock()
        return False

    def charge(self, bay):
        ok = yield from self.dock(bay)
        self.face = {"mode": "battery"}
        while ok and self.sen["battery"] < self.cfg["battery"]["full"]:
            self.light = "blue"
            yield
        return ok

    # ---------- billboard ----------
    def pick_board(self, stand):
        """Drive to the stand, put both hooks in the holes, lift and reverse away. Returns True if the arms feel the weight."""
        S = self.site.stands[stand]
        out = np.array([np.cos(S[2]), np.sin(S[2])])
        self.light = "amber"
        for attempt in range(3):
            if not (yield from self.goto(S[:2] + out * .75, tol=.05, yaw=wrap(S[2] + np.pi))):
                return False
            self.arms = lift_pose(-3)
            err = yield from self.align(S, STAND, .144, False, speed=.07, settle=2.0)
            if err is None or abs(err) > .006:                     # not straight enough: go back and try again
                self.tell("board_retry", error=err)
                yield from self._back(.45)
                continue
            self.safety.close = True
            yield from self._move_arms(-3, 52, 1.8)
            for a in np.linspace(0, 13, 40):
                self.arms = lift_pose(52, a)
                yield
            yield from self.wait(.4)
            yield from self._back(.45)
            self.safety.close = False
            return True
        self.arms = FOLD.copy()
        return False

    def place_board(self, stand):
        S = self.site.stands[stand]
        out = np.array([np.cos(S[2]), np.sin(S[2])])
        for attempt in range(3):
            if not (yield from self.goto(S[:2] + out * .75, speed=self.cfg["speed"]["carry"], tol=.05, yaw=wrap(S[2] + np.pi))):
                return False
            err = yield from self.align(S, STAND, .149, False, speed=.05, settle=2.0)
            if err is None or abs(err) > .008:
                yield from self._back(.45)
                continue
            self.safety.close = True
            for a in np.linspace(13, 0, 40):
                self.arms = lift_pose(52, a)
                yield
            yield from self._move_arms(52, -3, 2.4)
            yield from self.wait(.6)
            yield from self._back(.30)
            self.arms = FOLD.copy()
            yield from self.wait(.5)
            return True
        return False

    def _move_arms(self, u0, u1, seconds):
        n = int(seconds / .02)
        for k in range(n):
            s = (k + 1) / n
            self.arms = lift_pose(u0 + (u1 - u0) * s * s * (3 - 2 * s))
            yield

    def _back(self, dist, speed=.10):
        self.safety.close = True
        beside = lambda: len(self.scan) and ((self.scan[:, 0] < .1) & (np.hypot(*self.scan.T) < .65)).any()
        x0, h, end, patience = self.p[:2].copy(), self.p[2], self.t + 25, self.t + 10
        while np.hypot(*(self.p[:2] - x0)) < dist and self.t < end:
            wait = self.t < patience and beside()                  # let people go past: a swinging leg can tip a robot with a board
            self.want = (0.0, 0.0) if wait else (-speed, float(np.clip(1.5 * wrap(h - self.p[2]), -.3, .3)))
            yield
        self.safety.close = False

    def slide_in(self, pose, speed=.3, limit=14):
        """Straight, exact last stretch into a line of robots. pose: x, y, facing."""
        end = self.t + limit
        self.safety.narrow = True
        again, tries, held = False, 0, 0
        while self.t < end:
            c, s = np.cos(pose[2]), np.sin(pose[2])
            local = lambda q: (c * (q[0] - pose[0]) + s * (q[1] - pose[1]), -s * (q[0] - pose[0]) + c * (q[1] - pose[1]))
            (x, y), th = local(self.p), wrap(self.p[2] - pose[2])
            if x > -.004:
                break
            held = held + 1 if self.safety.reason == "something in the way" and not again else 0
            if held > 60 or not again and abs(y) > .035 and x > -.28 and tries < 2:              # too far to the side: back up and try again
                again, tries, since = True, tries + 1, self.t
            elif again and (x < -.55 or self.t - since > 3):
                again = False
            v = min(speed, .03 + np.sqrt(.5 * max(-x, 0))) * float(np.clip(1.25 - 9 * abs(y), .15, 1))
            aim = np.clip(-5 * y, -.9, .9)
            v *= abs(wrap(aim - th)) < .5                         # turn round first, then drive: rolling while turning ends beside the line
            if again:
                v, aim = -.13, np.clip(4 * y, -.4, .4)
            self.want = (v, float(np.clip(2.8 * wrap(aim - th), -1.4, 1.4)))
            yield
        self.safety.narrow = False
        yield from self.turn_to(pose[2], tol=.03, limit=3)
        return x > -.05 and abs(y) < .06
