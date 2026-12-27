"""The simulated side of the show: guests who react to the robots, the operator's hands, camera pictures, and trouble."""
import threading

import numpy as np

from sim.cameras import Cameras
from team import depth, finder
from team.vision import Vision


class Stage:
    def __init__(self, run, team, live=False, vision=True):
        self.run, self.team, self.w, self.live = run, team, run.world, live
        self.guest = {}                                 # robot -> person who follows it
        self.vision = Vision(4 if live else 1) if vision else None
        self.cams = Cameras(self.w) if vision else None
        self.pictures = {}                              # robot -> last camera picture with boxes
        self.last_shot = np.full(self.w.n, -9.0)
        self.busy = None
        self.measuring = None
        self.finder, self.finding = None, None          # object finder, loaded when it is needed first
        team.can_find = vision and all(f.is_file() for f in finder.FILES)
        self.sought_t = {}
        self.depth, self.depth_t = None, {}              # camera backup for a broken low sensor, loaded when needed
        for r in run.robots:
            r.seeking, r.all_things, r.looks = None, False, []
        self.reports = []
        self.taps = []                                  # guests about to press a face: (time, robot, happy)
        self.rng = np.random.default_rng(self.w.cfg["seed"])
        self.calls = {}                                 # robot -> how often it had to call its guest
        self.wifi_until = {}
        self.pushes = []
        self.interest = 0.0                             # how often guests get distracted
        for r in run.robots:
            r.look = False
        run.hooks.append(self.step)

    # ---------- people ----------
    def call_guest(self, xy, who=None):
        """Someone walks up to a place and waits for a robot."""
        P = self.w.people
        used = set(self.guest.values())
        c = [i for i in range(P.n) if P.active[i] and i not in used and P.state[i]["do"] in ("stand", "walk")]
        if who is None and not c:
            return None
        i = who if who is not None else min(c, key=lambda i: np.hypot(*(P.p[i] - xy)))
        P.state[i] = dict(do="walk", goal=np.array(xy, float), until=P.t + 60, hold=60)
        self.expect = i
        return i

    def step(self):
        P, t = self.w.people, self.w.t
        for i, k, d in self.team.events:
            if k == "say" and d.get("key") == "follow" and i not in self.guest:
                q = self.w.truth(i)[:2]                 # the nearest free person who hears it comes along
                used = set(self.guest.values())
                dist = [np.hypot(*(P.p[j] - q)) if P.active[j] and j not in used and P.state[j]["do"] != "script" else 99 for j in range(P.n)]
                j = int(np.argmin(dist))
                if dist[j] < 3.0:
                    self.guest[i] = j
                    P.guest(j, i, loses_interest=self.interest)
            elif k == "say" and d.get("key") == "will_guide":       # the person who spoke comes closer
                r = self.run.robots[i]
                s = self.team.site.stops["welcome"] if "welcome spot" in d.get("text", "") else r.p
                self.call_guest(s[:2] + 1.1 * np.array([np.cos(s[2]), np.sin(s[2])]))
            elif k == "say" and d.get("key") == "handover" and i in self.guest:
                j = self.guest.pop(i)
                self.guest[d["to"]] = j
                P.guest(j, d["to"])
            elif k == "say" and d.get("key") == "waiting" and i in self.guest and not P.state[self.guest[i]].get("gone"):
                self.calls[i] = self.calls.get(i, 0) + 1
                P.state[self.guest[i]]["pause"] = min(P.state[self.guest[i]].get("pause", 0), t + 1)
            elif k == "say" and d.get("key") == "arrived" or k == "guest_lost" or (k == "done" and d["job"] in ("guide", "tour")):
                j = self.guest.pop(i, None)
                if j is not None:
                    P.stand(j, seconds=12)
            elif k == "say" and d.get("key") == "exit":
                for j in np.flatnonzero(P.active):
                    if np.hypot(*(P.p[j] - self.w.truth(i)[:2])) < 7 and P.state[j]["do"] in ("stand", "walk", "queue"):
                        e = min(self.team.open_exits(), key=lambda e: np.hypot(*(e[:2] - P.p[j])))
                        P.state[j] = dict(do="walk", goal=e[:2].copy(), until=P.t + 60)
            elif k == "say" and d.get("key") == "rate":            # most guests press; those who were called often are less happy
                if self.rng.random() < .8:
                    self.taps.append((t + self.rng.uniform(1.5, 5), i, self.rng.random() < .9 - .15 * self.calls.pop(i, 0)))
            elif k == "load":
                if self.w.module[i] != "tray":
                    self.w.set_module(i, "tray")
                self.w.put_item(self.team.robots[i].job_info.get("item", "parcel"), i)
            elif k == "unload":
                self.w.take_item(self.team.robots[i].job_info.get("item", "parcel"))
            elif k == "report":
                self.reports.append(dict(t=t, robot=i, what=d["what"], at=d["at"], picture=self.pictures.get(i), lost=bool(d.get("lost"))))
                if d.get("lost") and self.pictures.get(i) and "found" not in d["what"]:
                    self._name(self.reports[-1], self.run.robots[i])
        for q in [q for q in self.taps if t > q[0]]:
            self.taps.remove(q)
            self.team.do_rate(q[1], q[2])
        for i, r in enumerate(self.run.robots):
            if r.job_name == "survey" and self.w.module[i] != "survey":
                self.w.set_module(i, "survey")
            if i in self.wifi_until and t > self.wifi_until[i]:
                del self.wifi_until[i]
                r.link = True
        self.pushes = [p for p in self.pushes if t < p[1] or self.w.push(p[0], 0, 0)]
        if self.vision:
            self._look()
            self._seek()
            self._backup()

    def _backup(self):
        """Robots with a broken low sensor: guess distances from the camera about three times a second."""
        for i, r in enumerate(self.run.robots):
            if r.sen is None or r.sen.get("near_ok", True):
                self.depth_t.pop(i, None)
                continue
            if i not in self.depth_t:
                self.depth_t[i] = -9.0
                self.team.alert(f"The low sensor of {r.name} is broken. It drives slowly" + (" and uses its camera instead" if depth.FILE.is_file() else ""), "amber")
            if self.w.t - self.depth_t[i] < .35 or not depth.FILE.is_file() or self.measuring and self.measuring.is_alive():
                continue
            self.depth_t[i], img, pose = self.w.t, self.cams.shot(i), r.p.copy()

            def f(r=r, img=img, pose=pose):
                self.depth = self.depth or depth.load(4 if self.live else 1)
                r.camera_near(self.depth.near(img), pose)
            if self.live:
                self.measuring = threading.Thread(target=f, daemon=True)
                self.measuring.start()
            else:
                f()
            return

    # ---------- finding things by name ----------
    def _work(self, f):
        """Slow picture work: beside the simulation when live, in step with it in the tests."""
        def go():
            self.finder = self.finder or finder.Finder(5 if self.live else 2)
            f()
        if self.live:
            self.finding = threading.Thread(target=go, daemon=True)
            self.finding.start()
        else:
            go()

    def _name(self, report, r):
        if not self.team.can_find:
            return
        img, d = report["picture"][0], np.array(report["at"][:2]) - r.p[:2]
        b = float((np.arctan2(d[1], d[0]) - r.p[2] + np.pi) % (2 * np.pi) - np.pi)

        def f():
            n = self.finder.name(img, b)
            if n:
                report["what"] = n
                self.team.alert(f"The thing that {r.name} found looks like this: {n}", at=report["at"])
        self._work(f)

    def _seek(self):
        """Robots that look for something: search their newest picture every 2.5 s."""
        if self.finding and self.finding.is_alive():
            return
        for r in self.run.robots:
            if r.seeking and self.w.t - self.sought_t.get(r.i, -9) > 2.5:
                self.sought_t[r.i] = t = self.w.t
                img, p, thing, scan = self.cams.shot(r.i), r.p.copy(), r.seeking, r.scan.copy()

                def f():
                    a = (self.finder.landmark if r.all_things else self.finder.find)(img, thing)
                    s = scan if r.all_things else r.to_robot(r.strangers()) if len(r.strangers()) else np.zeros((0, 2))      # distance from the LiDAR when it sees something there
                    k = np.abs(np.arctan2(s[:, 1], s[:, 0]) - a["bearing"]) < .06
                    n = float(np.median(np.hypot(*s[k].T)) if r.all_things else np.hypot(*s[k].T).min()) + .08 if k.sum() >= 2 else a["distance"]
                    if r.all_things and not .6 < n / a["distance"] < 1.7:      # the LiDAR looks over it, at the wall behind
                        n = a["distance"]
                    g = p[2] + a["bearing"]
                    r.sought = {**a, "t": t, "from": p.tolist(), "xy": [float(p[0] + n * np.cos(g)), float(p[1] + n * np.sin(g))]}
                    r.looks.append(r.sought)
                    if a["score"] > (finder.SURE_MARK if r.all_things else finder.SURE):
                        self.pictures[r.i] = (img, [])
                self._work(f)
                return

    # ---------- cameras ----------
    def _look(self):
        if self.busy and self.busy.is_alive():
            return
        t = self.w.t
        if not self.live and t - self.last_shot.max() < .2:             # one laptop looks at about 5 pictures a second, also in the tests
            return
        due = []
        for i, r in enumerate(self.run.robots):
            gap = .4 if r.look is True else 1.2 if r.look == "slow" else (3.0 if self.live else 1e9)
            late = t - self.last_shot[i] - gap
            if late > 0:
                due.append((late / gap, i))
        if not due:
            return
        i = max(due)[1]
        self.last_shot[i] = t
        img = self.cams.shot(i)
        r = self.run.robots[i]

        def work():
            found = self.vision.detect(img)
            self.found = (i, img, self.vision.locate(r, found))
        if self.live:
            self.busy = threading.Thread(target=lambda: (work(), self._seen()), daemon=True)
            self.busy.start()
        else:
            work()
            self._seen()

    def _seen(self):
        i, img, found = self.found
        self.pictures[i] = (img, found)
        self.team.saw(self.run.robots[i])

    def rescue(self, i):
        """A person lifts a fallen robot back on its wheels. Counted as a rescue in the tests."""
        if self.w.tilt(i) < 15:
            return False
        self.w.place(i, *self.w.truth(i))
        self.run.robots[i].safety.down[:] = [0, 0, 9.81]
        self.team.alert(f"Someone lifted {self.run.robots[i].name} back on its wheels", "red")
        return True

    # ---------- trouble maker ----------
    def trouble(self, kind, robot=0, on=True):
        w, P, t = self.w, self.w.people, self.w.t
        r = self.run.robots[robot]
        x, y, a = w.truth(robot)
        ahead = lambda d, s=0: (x + d * np.cos(a) - s * np.sin(a), y + d * np.sin(a) + s * np.cos(a))
        if kind == "wifi":
            r.link = False
            self.wifi_until[robot] = t + 5
        elif kind == "battery":
            w.battery[robot] = .19
        elif kind == "block":
            if on:
                c = w.site.d["rooms"].get("corridor", w.site.d["rooms"][w.site.d["zones"][0]])["rect"]
                w.set_prop("barrier", c[0] + (c[2] - c[0]) * .42, (c[1] + c[3]) / 2, 0)
            else:
                w.set_prop("barrier")
        elif kind == "child":
            i = next((j for j in range(P.n) if P.kind[j] == "child"), 0)
            lead = max(w.speed(robot), .1) * 1.0 + .55
            a, b = sorted([ahead(lead, -2.2), ahead(lead, 2.2)], key=lambda q: np.hypot(*(P.p[i] - q)))
            if np.hypot(*(P.p[i] - a)) > 2:                            # too far away to be there in time
                P.p[i] = a
            P.script(i, [b], 2.0, hold=6)
        elif kind == "glass":
            w.set_prop("glass", *ahead(1.6), np.degrees(a)) if on else w.set_prop("glass")
        elif kind == "low_box":
            w.set_prop("low_box", *ahead(1.5), np.degrees(a)) if on else w.set_prop("low_box")
        elif kind == "wet":
            w.set_prop("wet", *ahead(1.0)) if on else w.set_prop("wet")
        elif kind == "push":
            w.push(robot, -9 * np.sin(a), 9 * np.cos(a))
            self.pushes.append((robot, t + .25))
        elif kind == "sensor":
            (w.fault[robot].add if on else w.fault[robot].discard)("lidar")
        elif kind == "low_sensor":
            (w.fault[robot].add if on else w.fault[robot].discard)("close_range")
        elif kind == "estop":
            w.estop[robot] = on
        elif kind == "hand":
            c = [j for j in range(P.n) if P.active[j] and P.state[j]["do"] in ("stand", "walk")]
            if c:
                P.raise_hand(min(c, key=lambda j: np.hypot(*(P.p[j] - ahead(3)))))
        elif kind == "bag":                                                # a forgotten suitcase beside the way
            w.set_prop("bag", *(np.array(self.team.grid.cell(ahead(2.5, .5))) * self.team.grid.res), np.degrees(a) + 40) if on else w.set_prop("bag")
        elif kind == "voice":
            c = [j for j in range(P.n) if P.active[j] and np.hypot(*(P.p[j] - (x, y))) < 4.5]
            if not c:
                return "Nobody is near enough to be heard"
            j = min(c, key=lambda j: np.hypot(*(P.p[j] - (x, y))))
            P.stand(j, seconds=12)
            w.voice = (*P.p[j], t + 9)
        elif kind == "queue":
            P.make_queue(8) if on else P.end_queue()
        elif kind == "exit":
            e = self.team.site.d["exits"][-1]
            self.team.do_block_exit(e, on)
        else:
            return "Unknown trouble"
        return "OK"
