"""The team manager: gives out jobs, swaps robots, forms words, keeps the schedule and the battery plan.
It only knows what the robots tell it. It never sees true positions."""
import json
import threading
import urllib.request
from collections import Counter

import numpy as np
import yaml
from scipy.optimize import linear_sum_assignment

from common.site import ROOT
from robot.robot import FOLD, wrap
from team import explore, jobs
from team.autopilot import Autopilot
from voice_app import chat, commands
from voice_app.brain import Brain, is_health



class Team:
    def __init__(self, run, role=None):
        self.run, self.site, self.robots, self.cfg = run, run.world.site, run.robots, run.cfg
        self.grid = run.robots[0].grid
        self.quiet = False
        self.alerts, self.unanswered, self.log = [], [], []
        self.jobs = {}                         # robot -> job record, so that it can be handed over
        self.waiting = []                      # jobs with no free robot yet
        self.word, self.word_t = None, 0.0
        self.clock, self.clock_rate = 8 * 3600 + 40 * 60, 1.0
        self.reminded = set()
        self.idle_since = {}
        self.blocks = {}                       # cell -> until when
        self.blocked_exits = set()
        self.emergency_on = False
        self.people_seen = []                  # (x, y, time) from the cameras
        self.hands = {}
        self.auto = True                       # react by itself to hands, queues, low batteries, idle robots
        self.autopilot, self.pilot = False, Autopilot(self)       # finds work for idle robots
        self.survey_data = {}
        self.events = []                       # what the robots said and did, for the view and the simulated people
        self.queue_sent = -999
        self.stats, self.busy = Counter(), Counter()      # for the daily report
        self.voice_on = False
        self.chat_on, self.thinking = False, []        # general questions that the language model is working on
        self.can_find = False                  # is the object finder there?
        self.on_duty_low = 0.0
        for k in self.cfg["ai_drivers"]:
            self.do_policy(k, True)            # trained models drive side by side with the normal code
        self.set_role(role or self.cfg["role"])
        run.hooks.append(self.step)

    # ---------- roles ----------
    @staticmethod
    def roles():
        return {p.stem: yaml.safe_load(p.read_text())["name"] for p in sorted((ROOT / "config/roles").glob("*.yaml"))}

    def set_role(self, role):
        self.role_id = role
        self.brain = Brain(role)
        self.role = self.brain.role
        self.quiet = self.role["quiet"]
        for r in self.robots:
            r.quiet = self.quiet

    def stop_name(self, s):
        return str(s).replace("_", " ").capitalize()

    @property
    def t(self):
        return self.run.t

    # ---------- choosing robots ----------
    def ok(self, r, need=.0):
        return not r.safety.latched and r.link and not r.safety.link_lost and r.sen is not None and \
            r.sen["battery"] > self.cfg["battery"]["low"] + need

    def free(self, need=.03):
        out = []
        for r in self.robots:
            busy = r.job is not None and not (r.job_name == "charge" and r.sen["battery"] > .5) and r.job_name not in ("park", "host")
            if self.ok(r, need) and not busy and not r.sketch:                      # a robot without a floor plan only gets orders of its own
                out.append(r)
        return out

    def pick(self, xy, skip=()):
        """Nearest free robot; robots that already drove a lot come later, and hosts are taken last."""
        c = [r for r in self.free() if r.i not in skip]
        if not c:
            return None
        mean = np.mean([r.travelled for r in self.robots])
        return min(c, key=lambda r: self.grid.cost(r.p, xy) + .15 * (r.travelled - mean) + (4 if r.job_name == "host" else 0) + 4 * (.5 - min(r.sen["battery"], .5)))

    def give(self, r, name, gen, **info):
        if r.sketch and name != "walk":                        # all other jobs need the floor plan
            r.forget_plan(False)
        r.start(name, gen, **info)
        self.jobs[r.i] = dict(name=name, info=info, t=self.t)
        r.face = {"mode": "eyes"}

    def assign(self, name, xy, make, robot=None, **info):
        """Find a robot for a job, or keep the job until one is free."""
        r = self.robots[robot] if robot is not None else self.pick(xy)
        if r is None or (robot is not None and not self.ok(r)):
            if robot is None:
                self.waiting.append((name, xy, make, info))
                return "No robot is free. The job is waiting."
            return f"{r.name} is not ready"
        self.give(r, name, make(r), **info)
        return f"{r.name} takes the job: {name}"

    # ---------- words ----------
    def spell(self, text, hold=None):
        text = "".join(c for c in text.upper() if c.isalnum())[:12]
        team = [r for r in self.robots if self.ok(r) and r.job_name not in ("guide", "tour", "billboard", "deliver", "take_over")]
        if not text or not team:
            return "No letters or no free robots"
        n = min(len(team), len(text))
        pages = int(np.ceil(len(text) / n))
        n = int(np.ceil(len(text) / pages))
        S = self.site.stops["welcome"].copy()
        face = np.array([np.cos(S[2]), np.sin(S[2])])
        if any(r.safety.latched and np.hypot(*(r.p[:2] - S[:2])) < 1.3 for r in self.robots):
            S[:2] += 1.4 * face                                           # a stopped robot stands in the line: form the word in front of it
        side = np.array([np.sin(S[2]), -np.cos(S[2])])                    # from the first letter to the last, as the guests see it
        slots = [np.array([*(S[:2] - side * (k - (n - 1) / 2) * .33), S[2]]) for k in range(n)]
        letters = [[text[p * n + k] if p * n + k < len(text) else " " for p in range(pages)] for k in range(n)]
        back = face * .55
        cost = np.array([[self.grid.cost(r.p, s[:2] - back) for s in slots] for r in team])
        cost[~np.isfinite(cost)] = 1e3                                    # shut in at the moment: still gets a letter, but the last choice
        a, b = linear_sum_assignment(cost + 1e-3 * cost ** 2)             # shortest total way; the small extra keeps paths from crossing
        self.word, self.word_t = dict(text=text, pages=pages, robots=[team[i].i for i in a], start=self.t, ready=None, hold=hold), self.t
        for i, k in zip(a, b):
            self.give(team[i], "spell", jobs.spell(team[i], self, slots[k], letters[k], back=.95 if k % 2 else .5,
                                                    beside=[slots[j] for j in (k - 1, k + 1) if j < n] if k % 2 else []), text=text)   # staggered, so they do not wait for each other
        return f"{len(a)} robots spell {text}" + (f" in {pages} parts" if pages > 1 else "")

    def word_page(self):
        return int((self.t - (self.word_t if self.word and self.word["ready"] else self.t)) // 2.5) if self.word else 0

    def end_word(self):
        if self.word:
            for i in self.word["robots"]:
                if self.robots[i].job_name == "spell":
                    self.robots[i].stop_job()
                    self.robots[i].face = {"mode": "eyes"}
            self.word = None

    # ---------- commands from the dashboard, ROS and the show ----------
    def command(self, c):
        k = c.get("cmd")
        f = getattr(self, "do_" + str(k), None)
        if f is None:
            return f"Unknown command {k}"
        a = {x: v for x, v in c.items() if x != "cmd"}
        self.log.append((self.t, k, a))
        return f(**a) or "OK"

    def do_spell(self, text, **_):
        return self.spell(text)

    def do_guide(self, stop, start="welcome", robot=None, xy=None):
        begin = np.array(xy) if xy else start
        at = begin[:2] if xy else self.site.stops[start][:2]
        return self.assign("guide", at, lambda r: jobs.guide(r, self, begin, stop, self.quiet), robot, stop=stop, start=start)

    def do_tour(self, start="welcome", robot=None):
        stops = list(self.role["tour"]) or [s for s in self.site.d["rounds"] if s != start][:4]
        return self.assign("tour", self.site.stops[start][:2], lambda r: jobs.guide(r, self, start, None, self.quiet, stops=stops), robot,
                           stop=stops[0], stops=stops, start=start)

    def do_deliver(self, stop, start="help_desk", robot=None):
        if start not in self.site.stops:
            start = "issue_desk" if "issue_desk" in self.site.stops else "welcome"
        return self.assign("deliver", self.site.stops[start][:2], lambda r: jobs.deliver(r, self, start, stop), robot, stop=stop, need="tray")

    def do_rounds(self, robot=None):
        route = self.site.d["rounds"]
        return self.assign("rounds", self.site.stops[route[0]][:2], lambda r: jobs.rounds(r, self, route), robot, stop=route[-1])

    def do_lost(self, robot=None):
        """Walk the route and look for forgotten things."""
        route = self.site.d["rounds"]
        return self.assign("lost", self.site.stops[route[0]][:2], lambda r: jobs.rounds(r, self, route, lost=True), robot, stop=route[-1])

    def do_qr(self, robot, seconds=30):
        """Show a code that guests scan to get the map and the schedule on their phone."""
        r = self.robots[robot]
        r.face_until = (self.t + seconds, r.face, r.light)
        r.face = {"mode": "qr"}

    def do_rate(self, robot, happy):
        """The guest pressed a face."""
        r = self.robots[robot]
        if r.face.get("mode") != "rate" or "rated" in r.job_info:
            return "This robot does not ask for a rating now"
        r.job_info["rated"] = bool(happy)
        self.stats["happy" if happy else "sad"] += 1

    def do_survey(self, kind="temperature", robot=None):
        self.survey_data = {"kind": kind, "points": []}
        rect = self.site.d["survey"]["rect"]
        return self.assign("survey", rect[:2], lambda r: jobs.survey(r, self, kind, rect), robot, need="survey")

    def do_billboard(self, to=None, robot=None):
        if any(r.job_name == "billboard" for r in self.robots) or any(w[0] == "billboard" for w in self.waiting):
            return "A robot is already moving the billboard"              # two robots at one stand push each other over
        names = list(self.site.stands)
        a = self.board_at
        b = to if to in names else next(n for n in names if n != a)
        if a == b:
            return "The billboard is already there"
        return self.assign("billboard", self.site.stands[a][:2], lambda r: jobs.billboard(r, self, a, b), robot, to=b)

    def do_announce(self, text, robot=None):
        for r in self.robots if robot is None else [self.robots[robot]]:
            r.say(text, key="announce")
            r.job_info["answer_until"] = self.t + 8
            r.face_until = (self.t + 8, r.face, r.light)
            r.face, r.light = {"mode": "caption", "text": text}, "amber"

    def do_ask(self, text, robot=None):
        """A typed or spoken sentence: one of the fixed commands, or a question that the facts file answers."""
        c = None if is_health(text) else commands.parse(text, self.robots[robot].site.stops if robot is not None else self.site.stops)        # health always gets the first-aid answer
        if c:
            return self.obey(c, self.robots[robot] if robot is not None else self.pick(self.site.stops["welcome"][:2]) or self.robots[0])
        a = self.answer(text)
        self.stats["question"] += 1
        r = self.robots[robot] if robot is not None else self.pick(self.site.stops["welcome"][:2]) or self.robots[0]
        if a.get("general") and self.chat_on:                             # takes a second or two: the robots go on meanwhile
            q = dict(robot=r, text=text, unknown=a, reply=None, done=False)
            threading.Thread(target=self._think, args=(q, self.clock_text()), daemon=True).start()
            self.thinking.append(q)
            a = dict(text="Let me think.", kind="wait")
        return self._reply(r, text, a)

    def _think(self, q, clock):
        q["answer"] = chat.general(q["text"], clock)
        q["done"] = True

    def _reply(self, r, text, a):
        """The robot says and shows an answer."""
        self.stats["unknown"] += a["kind"] == "unknown"
        r.say(a["text"], key="answer")
        if getattr(r, "face_until", None):                                # still showing the last caption: put the older face back first
            r.face, r.light = r.face_until[1], r.face_until[2]
        r.face_until = (self.t + 8, r.face, r.light)
        r.face, r.light = {"mode": "caption", "text": a["text"]}, "amber"
        if a["kind"] == "health":
            self.alert(f"Health question to {r.name}: “{text}”", "red", r.p)
        elif a["kind"] == "unknown":
            self.unanswered.append(dict(t=self.t, text=text, robot=r.name))
            self.alert(f"{r.name} needs a volunteer: “{text}”", "amber", r.p)
        return a["text"]

    def obey(self, c, r):
        """A guest's spoken wish. Only these fixed commands exist; the safety controller still checks every movement."""
        k, say = c["cmd"], None
        if k == "stop":
            self.do_stop(r.i)
            return f"{r.name} stops. The operator must release it."
        if k == "volunteer":
            self.alert(f"{r.name}: a guest asks for a volunteer", "amber", r.p)
            say = jobs.TEXT["volunteer"]
        elif k == "charge":
            self.do_charge(r.i)
            say = "I go to my charging bay."
        elif k == "walk":
            say = self.do_walk(c["steps"], r.i)
        elif k == "find":
            say = self.do_find(c["thing"], None if r.job is not None and r.job_name != "host" else r.i)
        elif r.job_name in ("guide", "tour", "billboard", "deliver", "take_over"):
            say = "I am busy with somebody else. Please ask the robot next to me."
        elif k == "tour":
            self.do_tour(robot=r.i)
            say = "Let us start the tour at the welcome spot."
        else:
            here = not r.docked                                       # a robot in its bay meets the guest at the welcome spot
            self.do_guide(c["stop"], robot=r.i, xy=r.p.tolist() if here else None)
            say = f"I will take you to the {self.stop_name(c['stop']).lower()}. " + ("Please stand in front of me." if here else "Please wait at the welcome spot.")
        r.say(say, key="will_guide" if k in ("guide", "tour") else "answer")
        return say

    def do_walk(self, steps, robot=None):
        """Follow directions, for example past the bench and then to the green plant."""
        if not self.can_find and any(w and w not in self.site.stops for _, w in steps):
            return "The object finder is not installed. Run tools/get_model.sh"
        a = self.assign("walk", self.robots[robot].p[:2] if robot is not None else self.site.stops["welcome"][:2], lambda r: explore.walk(r, self, steps), robot)
        words = ", then ".join(f"{h} {'' if h in ('left', 'right', 'back') else 'the '}{w.replace('_', ' ')}".strip() for h, w in steps)
        return f"I go {words}." if "takes" in a else a

    def do_unknown(self, robot, on):
        """Let one robot work without the floor plan: it draws its own map."""
        r = self.robots[int(robot)]
        r.stop_job()
        r.forget_plan(on)
        self.alert(f"{r.name} " + ("put the floor plan away and draws its own map" if on else "uses the floor plan again"), at=r.p)

    def do_find(self, thing, robot=None):
        """Look for one thing by name, for example a blue suitcase."""
        thing = "".join(q for q in str(thing).lower() if q.isalnum() or q in " -").strip()[:40]
        if not thing:
            return "Please say what to look for"
        if not self.can_find:
            return "The object finder is not installed. Run tools/get_model.sh"
        if robot is not None and self.robots[robot].sketch:
            return self.do_walk([("to", thing)], robot)
        self.assign("find", self.site.stops[self.site.d["rounds"][0]][:2], lambda r: jobs.seek(r, self, thing), robot, thing=thing)
        return f"We look for: {thing}"

    def do_autopilot(self, on):
        self.autopilot = bool(on)

    def answer(self, text):
        """Ask the voice app; if it is off, use the same facts with simple matching here."""
        if self.voice_on:
            try:
                q = urllib.request.Request("http://127.0.0.1:8000/ask", json.dumps(dict(text=text, role=self.role_id)).encode(),
                                           {"Content-Type": "application/json"})
                return json.load(urllib.request.urlopen(q, timeout=1.5))
            except OSError:
                self.voice_on = False
        return self.brain.answer(text)

    def do_help(self, xy, **_):
        return self.assign("help", xy, lambda r: jobs.help_person(r, self, xy), None, at=list(xy))

    def do_host(self, stop, robot=None):
        return self.assign("host", self.site.stops[stop][:2], lambda r: jobs.host(r, self, stop), robot, stop=stop)

    def do_queue(self, stop="food_court"):
        self.queue_sent = self.t
        if stop not in self.site.stops:
            stop = "welcome"
        for dx in (-.8, .8):
            self.assign("attend", self.site.stops[stop][:2], lambda r, dx=dx: jobs.attend(r, self, stop, (dx, 0), "queue", 45), None, stop=stop)

    def do_charge(self, robot=None):
        for r in self.robots if robot is None else [self.robots[robot]]:
            if not r.sen["charging"]:
                self.give(r, "charge", r.charge(r.i))

    def do_goto(self, robot, x, y, yaw=None):
        r = self.robots[robot]
        self.give(r, "goto", jobs.go_to(r, self, (x, y), yaw))

    def do_wave(self, robot):
        self.give(self.robots[robot], "wave", jobs.wave(self.robots[robot]))

    def do_stop(self, robot=None):
        """The operator's stop: end the job and hold still until released."""
        for r in self.robots if robot is None else [self.robots[robot]]:
            r.stop_job()
            r.safety.latched = "operator stop"
            self.jobs.pop(r.i, None)
        if robot is None:
            self.waiting.clear()
            self.end_word()
            self.emergency_on = False

    def do_release(self, robot=None):
        for r in self.robots if robot is None else [self.robots[robot]]:
            if r.safety.latched == "operator stop":
                r.safety.latched = None
            r.safety.release()

    def do_cancel(self, robot):
        self.robots[robot].stop_job()
        self.robots[robot].face = {"mode": "eyes"}

    def do_quiet(self, on):
        self.quiet = bool(on)
        for r in self.robots:
            r.quiet = self.quiet

    def do_auto(self, on):
        self.auto = bool(on)

    def do_policy(self, name, on):
        from train.policy import load_policy
        for r in self.robots:
            if on:
                p = load_policy(name)
                if p is None:
                    return "No trained model for this yet"
                r.policies[name] = p
            else:
                r.policies.pop(name, None)

    # ---------- emergency ----------
    def do_emergency(self, on=True):
        self.end_word()
        self.waiting.clear()
        self.emergency_on = bool(on)
        if not on:
            for r in self.robots:
                if r.job_name == "emergency":
                    r.stop_job()
                    r.face = {"mode": "eyes"}
            return "Emergency mode is off"
        self.alert("Emergency mode: robots point to the exits", "red")
        spots = self.exit_spots(len(self.robots) + 3)                 # three more, for when somebody stands in the way
        team = [r for r in self.robots if self.ok(r, -.15)]
        cost = np.array([[self.grid.cost(r.p, s) for s in spots[:len(self.robots)]] for r in team])
        for i, k in zip(*linear_sum_assignment(np.nan_to_num(cost, posinf=1e4))):
            r, s = team[i], spots[k]
            r.arms = FOLD.copy()
            spare = sorted((q for j, q in enumerate(spots) if j >= len(self.robots)), key=lambda q: np.hypot(*(q - s)))
            self.give(r, "emergency", jobs.emergency(r, self, [s, *spare]))

    def open_exits(self):
        return [self.site.stops[e] for e in self.site.d["exits"] if e not in self.blocked_exits]

    def exit_direction(self, p):
        """Which way to walk from p to the nearest open exit."""
        best = None
        for e in self.open_exits():
            c = self.grid.cost(p, e)
            if np.isfinite(c) and (best is None or c < best[0]):
                best = c, e
        if best is None:
            return 0.0
        path = self.grid.path(p, best[1])
        q = path[min(12, len(path) - 1)] - p[:2]
        return float(np.arctan2(q[1], q[0]))

    def exit_spots(self, n):
        """Places beside the escape paths: near a wall, not in the middle, well spread."""
        cl = self.grid.clear
        c = np.argwhere((cl > .48) & (cl < .62)) * self.grid.res
        in_hall = [r["rect"] for k, r in self.site.d["rooms"].items() if k in ("lobby", "corridor", "hall", "reading")]
        c = np.array([p for p in c if any(a + .5 < p[0] < e - .5 and b + .2 < p[1] < f - .2 for a, b, e, f in in_hall)])
        paths = [self.grid.path(a, b) for a in self.site.stops.values() for b in self.open_exits()]
        P = np.vstack([p for p in paths if p is not None])
        d = np.array([np.hypot(*(P - q).T).min() for q in c])
        c = c[(d > .45) & (d < 2.2)] if ((d > .45) & (d < 2.2)).sum() >= n else c
        exits = np.array([e[:2] for e in self.open_exits()])
        out = [c[np.argmin(np.abs(np.hypot(*(c - exits[0]).T) - 2.5))]]
        while len(out) < n:
            out.append(c[np.argmax(np.min([np.hypot(*(c - o).T) for o in out], axis=0))])
        return out

    def do_block_exit(self, name, on=True):
        (self.blocked_exits.add if on else self.blocked_exits.discard)(name)

    # ---------- cover for each other ----------
    def cover(self, r, early=False):
        """r cannot go on. Give its job to another robot, including a guest who is halfway."""
        rec, name = self.jobs.get(r.i), r.job_name
        if name not in ("guide", "tour", "host", "attend", "rounds"):
            return False
        n = self.pick(r.p[:2], skip=[r.i] + [q.i for q in self.robots if early and not (q.job is None and self.ok(q, .75))])
        if n is None:
            return False
        info = dict(r.job_info)
        self.log.append((self.t, "cover", dict(old=r.i, new=n.i, job=name)))
        if name in ("guide", "tour") and r.guest is not None and "leg" in info:
            r.job_info["swap"] = True
            self.give(n, "take_over", jobs.take_over(n, self, r.i), old=r.i, job=name, **{k: v for k, v in info.items() if k in ("stop", "stops", "leg")})
            return True
        if name in ("guide", "tour"):
            r.stop_job()
            self.do_guide(info["stop"], info["start"], n.i) if name == "guide" else self.do_tour(info["start"], n.i)
        elif name == "host":
            self.do_host(info["stop"], n.i)
        elif name == "rounds":
            self.do_rounds(n.i)
        else:
            self.give(n, "attend", jobs.attend(n, self, info["stop"], (.8, 0), "queue", 40), stop=info["stop"])
        self.alert(f"{n.name} covers for {r.name}: {name}", "green")
        return False

    def _handover(self, n, info):
        r = self.robots[info["old"]]
        guest, look = None if r.guest is None else r.guest.copy(), r.guest_look
        jobs.speak(r, self, "handover", to=n.i)
        r.stop_job()
        r.face = {"mode": "eyes"}
        self.alert(f"{n.name} covers for {r.name} and takes the guest", "green")
        stops = info.get("stops")
        self.give(n, info["job"], jobs.guide(n, self, None, info["stop"], self.quiet, guest=guest, look=look, stops=stops, first=info.get("leg", 0) if stops else 0),
                  stop=info["stop"], stops=stops, start="welcome")
        jobs.speak(n, self, "follow")

    # ---------- every step ----------
    def alert(self, text, level="amber", at=None):
        self.alerts.append(dict(t=round(self.t, 1), clock=self.clock_text(), text=text, level=level, at=None if at is None else [round(float(v), 2) for v in at[:2]]))
        self.alerts = self.alerts[-60:]

    def clock_text(self):
        return f"{int(self.clock // 3600) % 24:02d}:{int(self.clock // 60) % 60:02d}"

    def step(self):
        dt = .02
        self.clock += dt * self.clock_rate
        self.events = []
        for q in [q for q in self.thinking if q["done"]]:
            self.thinking.remove(q)
            self._reply(q["robot"], q["text"], dict(text=q["answer"], kind="general") if q["answer"] else q["unknown"])
            if q["reply"]:
                q["reply"](q["answer"] + " (AI answer, it can be wrong)" if q["answer"] else q["unknown"]["text"])
        for r in self.robots:
            if r.out:
                msgs, r.out = r.out, []
                for k, d in msgs:
                    self.events.append((r.i, k, d))
                    self._heard(r, k, d)
            u = getattr(r, "face_until", None)
            if u and self.t > u[0]:
                if r.face.get("mode") in ("caption", "qr"):
                    r.face, r.light = u[1], u[2]
                r.face_until = None
        if self.word:
            w = self.word
            R = [self.robots[i] for i in w["robots"]]
            if w["ready"] is None and all("ready" in r.job_info for r in R if r.job_name == "spell") and any(r.job_name == "spell" for r in R):
                w["ready"] = self.word_t = self.t
                w["took"] = self.t - w["start"]
                self.stats["word"] += 1
            lost = [r for r in R if r.job_name != "spell" or not self.ok(r, -.1)]
            if len(lost) == len(R):                                       # everybody got another job: the word is over
                self.word = None
            elif lost:                                                    # re-form with those that are left
                text = w["text"]
                for r in lost:
                    if r.job_name == "spell":
                        r.stop_job()
                self.alert(f"{', '.join(r.name for r in lost)} left the word. The others form it again.")
                self.spell(text, w["hold"])
            elif w["hold"] and w["ready"] and self.t - w["ready"] > w["hold"]:
                self.end_word()
        if self.run.world.k % 25 == 0:
            self._slow()

    def _heard(self, r, k, d):
        if k == "alert":
            self.alert(d["text"], at=d.get("at"))
        elif k == "blocked":
            for q in d["points"]:
                self.blocks[tuple(np.round(q / self.grid.res).astype(int))] = self.t + 45
            self._paint_blocks()
            if self.jobs.get(r.i, {}).get("name") == "rounds":
                self.alert(f"{r.name}: something new blocks the way", at=d["at"])
        elif k == "stuck":
            self.alert(f"{r.name} cannot find a way", at=d["at"])
        elif k == "done":
            self.jobs.pop(r.i, None)
            r.face = {"mode": "eyes"}
            self.stats[d["job"]] += bool(d["ok"])
            for n in self.robots:                                         # it arrived before the helper came: no swap needed
                if n.job_name == "take_over" and n.job_info["old"] == r.i:
                    n.stop_job()
                    self.jobs.pop(n.i, None)
            if d["job"] == "take_over" and d["ok"]:
                self._handover(r, d["info"])
            elif d["job"] == "billboard" and d["ok"]:
                self.board_at = d["info"]["to"]
        elif k == "report":
            z = self.site.room_at(d["at"][:2])
            self.alert(f"{r.name}: {d['what']}" + (f" in the {self.stop_name(z).lower()}" if z else ""), at=d["at"])
            self.stats["lost"] += bool(d.get("lost"))
        elif k == "guest_lost":
            self.stats["guest_lost"] += 1

    board_at = property(lambda self: self.__dict__.get("_board", self.site.d["board_on"]), lambda self, v: self.__dict__.__setitem__("_board", v))

    def _paint_blocks(self):
        g = np.zeros(self.grid.shape, bool)
        r = 2
        for (x, y) in self.blocks:
            g[max(x - r, 0):x + r + 1, max(y - r, 0):y + r + 1] = True
        self.grid.set_blocked(g)

    def site_free(self, q):
        return bool(self.grid.free[tuple(np.round(np.array(q) / self.grid.res).astype(int))])

    def saw(self, r):
        """Called when a camera picture of robot r has been looked at."""
        self.people_seen = [p for p in self.people_seen if self.t - p[2] < 12]
        for f in r.seen:
            if f["score"] < .45 or np.hypot(*(np.array(f["xy"]) - r.p[:2])) > 9:
                continue
            self.people_seen = [p for p in self.people_seen if np.hypot(p[0] - f["xy"][0], p[1] - f["xy"][1]) > .7] + [(*f["xy"], self.t)]
            if f["hand"] and self.auto and not self.emergency_on:
                key = tuple(np.round(np.array(f["xy"]) / 1.5).astype(int))
                self.hands[key] = self.hands.get(key, 0) + 1
                if self.hands[key] == 2 and not any(j["name"] == "help" and np.hypot(*(np.array(j["info"]["at"]) - f["xy"])) < 2.5 for j in self.jobs.values()):
                    self.alert(f"Raised hand seen by {r.name}", "amber", f["xy"])
                    self.do_help(f["xy"])

    def crowd(self):
        """People counted by the cameras in each area."""
        out = {z: 0 for z in self.site.d["zones"]}
        for x, y, _ in self.people_seen:
            z = self.site.room_at((x, y))
            if z in out:
                out[z] += 1
        return out

    def on_duty(self):
        return sum(self.ok(r) and not (r.job_name == "charge" and r.sen["battery"] < .5) for r in self.robots)

    def _slow(self):
        """Twice a second: batteries, waiting jobs, reminders, idle robots."""
        self.pilot.step()
        old = [k for k, v in self.blocks.items() if v < self.t]
        if old:
            for k in old:
                del self.blocks[k]
            self._paint_blocks()
        self.hands = {k: v for k, v in self.hands.items() if self.t % 40 > 1}
        self.busy.update({z: n for z, n in self.crowd().items() if n})
        # charge one robot early, so that they do not all run low together
        R = [r for r in self.robots if r.sen is not None]
        early = None
        if self.auto and len(R) > 1 and not self.word and sum(r.job_name == "charge" and r.sen["battery"] < .9 for r in R) < 2:
            weak = min((r for r in R if r.job_name != "charge"), key=lambda r: r.sen["battery"], default=None)
            early = weak if weak and weak.sen["battery"] < .65 and (weak.job is None or weak.job_name in ("host", "rounds", "attend") and any(q.job is None and self.ok(q, .75) for q in R)) else None
        for r in R:
            if r.job_info.get("sampling") and r.job_name == "survey":
                self.survey_data["points"].append((round(float(r.p[0]), 2), round(float(r.p[1]), 2), self.run.world.env_at(r.i, r.job_info["sampling"])))
            low = r.sen["battery"] < self.cfg["battery"]["low"] or r is early
            if (low or r.safety.latched in ("red button",)) and r.job is not None and r.job_name not in ("charge", "billboard", "deliver", "emergency", "park") and not r.job_info.get("arrived"):
                if any(j["name"] == "take_over" and j["info"]["old"] == r.i for j in self.jobs.values()):
                    continue
                handing = self.cover(r, r is early)
                if not handing and (r.sen["battery"] < .12 or r.job_name not in ("guide", "tour")):
                    r.stop_job()
            if low and r.job is None and not r.safety.latched and not r.sen["charging"]:
                self.give(r, "charge", r.charge(r.i))
                self.alert(f"{r.name} is low on battery and goes to charge", "amber")
            if self.auto and r.job is None and not r.docked and r.sen["loud"] > .2 and self.ok(r):
                self.give(r, "listen", jobs.listen(r, self))
            elif self.auto and r.job is None and not r.docked and not self.emergency_on and self.ok(r):
                t0 = self.idle_since.setdefault(r.i, self.t)
                if self.t - t0 > 12:
                    self.give(r, "park", r.dock(r.i))
            else:
                self.idle_since.pop(r.i, None)
        if self.waiting and self.free():
            name, xy, make, info = self.waiting.pop(0)
            self.assign(name, xy, make, **info)
        for s in self.role["schedule"]:
            h, m = map(int, s["time"].split(":"))
            left = h * 3600 + m * 60 - self.clock
            if 0 < left <= 600 and s["time"] not in self.reminded:
                self.reminded.add(s["time"])
                self.do_announce(f"{s['title']} starts in ten minutes at the {self.stop_name(s['stop']).lower()}.")
        if self.auto and not self.emergency_on and self.crowd().get("food", 0) >= 5 and self.t - self.queue_sent > 90:
            self.alert("The cameras see a queue at the food court. Two robots go there.", "amber")
            self.do_queue()
