"""One event day in about three minutes. Every step uses the real functions; only the wall clock jumps between scenes."""
import numpy as np


class Day:
    def __init__(self, live):
        self.live, self.team, self.stage = live, live.team, live.stage
        self.paused = False
        self.title, self.text, self.shot = "", "", dict(kind="wide")
        self.k, self.n = 0, 10
        self.play = self.script()

    def info(self):
        return dict(title=self.title, text=self.text, shot=self.shot, paused=self.paused, step=self.k, of=self.n)

    def step(self):
        if self.paused or self.play is None:
            return
        try:
            next(self.play)
        except StopIteration:
            self.play = None

    def stop(self):
        self.play = None

    def scene(self, clock, title, text, **shot):
        h, m = map(int, clock.split(":"))
        self.team.clock = h * 3600 + m * 60
        self.k += 1
        self.title, self.text, self.shot = f"{clock}  {title}", text, shot

    def wait(self, seconds, until=None):
        end = self.team.t + seconds
        while self.team.t < end and not (until and until()):
            yield

    def clear(self):
        """Robots become free for the next scene; robots that carry something finish first."""
        for r in self.team.robots:
            if r.job_name in ("host", "attend", "park", "help", "guide", "goto") and r.job_name != "billboard":
                r.stop_job()
        for r in self.team.robots:                                       # the operator lets a bumped robot drive again
            if r.safety.latched:
                self.stage.rescue(r.i)
                self.team.alert(f"The operator releases {r.name} ({r.safety.latched})", "green")
                self.team.do_release(r.i)

    def script(self):
        T, S, w = self.team, self.stage, self.live.run.world
        P = w.people
        T.auto, T.clock_rate = False, 1
        P.set_active(16)
        self.scene("08:45", "Good morning", "All five robots leave their charging bays and spell HELLO at the entrance.", kind="point", at=[1.8, 5.6], dist=5, side=-.6)
        yield from self.wait(1.5)
        T.do_spell("HELLO")
        yield from self.wait(45, lambda: T.word and T.word["ready"])
        self.shot = dict(kind="word")
        for i in range(3):
            S.call_guest((.9, 3.9 + i * .6))
        yield from self.wait(5)
        T.end_word()

        self.scene("09:15", "Guests arrive", "Two robots guide guests. The other three answer questions.", kind="job", job="guide")
        free = sorted(T.robots, key=lambda r: r.p[1])
        T.do_guide("food_court", "welcome", free[0].i)
        T.do_guide("water", "help_desk", free[1].i)
        S.call_guest(np.array([1.1, 4.5]))
        S.call_guest(np.array([6.6, 3.2]))
        for r, s in zip(free[2:], ("lab", "exit_a", "workshop")):
            T.do_host(s, r.i)
        yield from self.wait(17)
        T.do_ask("Where is the robotics lab?", free[2].i)
        yield from self.wait(6)
        T.do_ask("Where can I drink water?", free[3].i)
        yield from self.wait(6)
        T.do_ask("Where is the washroom?", free[2].i)
        yield from self.wait(60, lambda: not any(r.job_name == "guide" for r in T.robots))

        self.scene("10:30", "The billboard moves", "One robot lifts the HALL B billboard with its two hooks and carries it to the right door.", kind="job", job="billboard")
        self.clear()
        T.do_billboard("hall_b")
        yield from self.wait(85, lambda: T.board_at == "hall_b" or not any(r.job_name == "billboard" for r in T.robots))

        self.scene("10:50", "Ten minutes to go", "Every screen announces the next session.", kind="point", at=[9, 6], dist=8, side=2.9)
        yield from self.wait(7)
        self.scene("11:00", "Covering for each other", "One robot has a low battery. Another one takes over its guest, and it goes to charge.", kind="job", job="guide")
        S.call_guest(np.array([5.5, 3.4]))
        T.do_guide("workshop", "help_desk")
        old = next((r for r in T.robots if r.job_name == "guide"), None)
        yield from self.wait(40, lambda: old is None or "leg" in old.job_info)
        yield from self.wait(5)
        if old:
            w.battery[old.i] = .19
        yield from self.wait(28, lambda: old is None or old.job_name == "charge" and not any(r.job_name == "take_over" for r in T.robots))
        yield from self.wait(6)

        self.scene("13:00", "Lunch", "The cameras see a queue at the food court. Two robots go there.", kind="point", at=[10, 11.2], dist=5.5, side=-1.9)
        P.make_queue(8)
        T.do_queue()
        yield from self.wait(24)

        self.scene("14:30", "A child runs across", "The robot sees the legs, stops, waits and goes on.", kind="job", job="goto")
        self.clear()
        P.end_queue()
        r = min(T.robots, key=lambda r: 99 if r.job_name in ("charge", "billboard") or not T.ok(r) else T.grid.cost(r.p, (13, 5.6)))
        T.do_goto(r.i, 5.5, 5.4)
        yield from self.wait(30, lambda: r.job is None)
        T.do_goto(r.i, 12.8, 5.6)
        yield from self.wait(6, lambda: r.loc.v > .4)
        yield from self.wait(1.5)
        S.trouble("child", r.i)
        yield from self.wait(18, lambda: r.job is None)

        self.scene("15:30", "Emergency drill", "All robots stand clear of the path and point to the nearest exit.", kind="point", at=[8, 5.5], dist=9, side=-2.4)
        self.clear()
        T.do_emergency(True)
        yield from self.wait(24)
        self.shot = dict(kind="job", job="emergency")
        yield from self.wait(8)
        T.do_emergency(False)

        self.scene("16:30", "Goodbye", "The team spells BYE and returns to charge.", kind="word")
        T.do_spell("BYE")
        for r in T.robots:                                               # no letter: go home already
            if T.word and r.i not in T.word["robots"] and T.ok(r):
                T.do_charge(r.i)
        yield from self.wait(48, lambda: T.word and T.word["ready"])
        yield from self.wait(6)
        T.end_word()
        self.scene("17:05", "Charging", "Good night!", kind="point", at=[.8, 8.6], dist=4.5, side=-.5)
        self.clear()
        T.do_charge()
        yield from self.wait(100, lambda: all(r.docked for r in T.robots))
        self.text = "The end. These were the real functions, not a recording."
