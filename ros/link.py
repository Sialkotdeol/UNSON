"""The simulator's side of the ROS 2 bridge. The bridge is a program of its own, so ROS work never slows the physics.
Only things that a real robot also knows are sent. True positions are not."""
import queue
import threading
from multiprocessing.connection import Listener

import numpy as np

from common.site import ROOT

SOCKET = str(ROOT / ".run/ros.sock")


class RosLink:
    def __init__(self, live):
        self.live, self.clients = live, 0
        self.inbox = queue.Queue()
        self.out = queue.Queue(4)
        self.k = 0
        self.scans, self.shots, self.alert_t = {}, {}, 0.0
        (ROOT / ".run").mkdir(exist_ok=True)
        (ROOT / ".run/ros.sock").unlink(missing_ok=True)
        save_map(live.run.world.site)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        door = Listener(SOCKET, "AF_UNIX")
        while True:
            c = door.accept()
            self.scans, self.shots, self.clients = {}, {}, 1
            threading.Thread(target=self._read, args=(c,), daemon=True).start()
            while self.clients:
                try:
                    c.send(self.out.get(timeout=1))
                except queue.Empty:
                    pass
                except OSError:
                    self.clients = 0

    def _read(self, c):
        try:
            while True:
                self.inbox.put(c.recv())
        except (EOFError, OSError):
            self.clients = 0

    def step(self):
        """Called by the simulator after every 20 ms step."""
        run, team = self.live.run, self.live.team
        while not self.inbox.empty():
            i, k, a = self.inbox.get()
            if i is None or i < len(run.robots):
                try:
                    self._do(run, team, i, k, a)
                except Exception as e:                       # a wrong message must not stop the simulation
                    team.alert(f"ROS 2 message {k} was wrong: {e}")
        if not self.clients or self.out.full():
            return
        self.k += 1
        R = []
        for r in run.robots:
            s = r.sen
            d = dict(enc=s["enc"], gyro=s["gyro"], accel=s["accel"], cliff=s["cliff"], bumper=s["bumper"], estop=s["estop"], arms=s["arms"], odom=r.odom.copy(),
                     v=r.loc.v, w=r.loc.w, est=r.p.copy(), battery=s["battery"], power=s["power"], charging=s["charging"], name=r.name, job=r.job_name,
                     state=r.safety.latched or r.safety.reason, stopped=bool(r.safety.latched), gap=r.safety.gap)
            if self.scans.get(r.i) != r.scan_n and hasattr(r, "ranges"):
                self.scans[r.i] = r.scan_n
                d["scan"] = np.asarray(r.ranges, np.float32)
            shot = self.live.stage.pictures.get(r.i)
            if shot and self.shots.get(r.i) is not shot[0]:
                self.shots[r.i] = shot[0]
                d["image"] = shot[0]
            R.append(d)
        w = team.word
        new = [a for a in team.alerts if a["t"] > self.alert_t]
        self.alert_t = max([self.alert_t] + [a["t"] for a in new])
        self.out.put(dict(t=run.t, robots=R, alerts=new, team=dict(clock=team.clock_text(), role=team.role_id, word=w["text"] if w else "", ready=bool(w and w["ready"]),
                                                                  emergency=team.emergency_on, duty=team.on_duty(), waiting=len(team.waiting))))

    def _do(self, run, team, i, k, a):
        r = run.robots[i] if i is not None else None
        if k == "cmd_vel":                                   # goes through the safety controller like everything else
            r.manual = (float(a[0]), float(a[1]), run.t)
            r.docked = False
        elif k == "goal":
            if a["stop"] and a["stop"] not in team.site.stops:
                raise ValueError(f"unknown stop {a['stop']}")
            x, y, yaw = team.site.stops[a["stop"]] if a["stop"] else (a["x"], a["y"], a["yaw"])
            team.do_goto(i, float(x), float(y), float(yaw))
        elif k == "face":
            r.face = a
        elif k == "light" and a in ("green", "amber", "blue"):   # red belongs to the safety controller
            r.light = a
        elif k == "say":
            r.say(a["text"], a["lang"] or "en")
        elif k == "arms":
            r.arms = np.clip(np.array(a, float), -2.6, 2.6)
        elif k == "command":
            team.command(dict(a, cmd=a["cmd"]))


def save_map(site):
    """Write the floor plan as a ROS map (.run/map.pgm and .yaml) for Nav2. Solid things only, as the LiDAR sees them, plus the stairs."""
    a = np.where(site.scan_dist <= .02, 0, 254).astype(np.uint8)
    for x0, y0, x1, y1 in site.d["pits"]:
        c = (np.array([x0, y0, x1, y1]) / site.res).round().astype(int)
        a[max(c[0], 0):c[2] + 1, max(c[1], 0):c[3] + 1] = 0
    img = a.T[::-1]
    (ROOT / ".run/map.pgm").write_bytes(b"P5\n%d %d\n255\n" % img.shape[::-1] + img.tobytes())
    (ROOT / ".run/map.yaml").write_text(f"image: map.pgm\nresolution: {site.res}\norigin: [0.0, 0.0, 0.0]\nnegate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.25\nmode: trinary\n")
