"""The team finds its own work: robots stand where guests need them, look for lost things, and do the night rounds.
It only gives normal jobs. The operator's jobs always come first, and the safety controller stays in charge."""

EVERY = {"lost": 90 * 60, "rounds": 60 * 60}               # wall clock seconds between two patrols


class Autopilot:
    def __init__(self, team):
        self.team, self.next, self.done = team, 0.0, {}

    def step(self):
        T = self.team
        if not (T.autopilot and T.auto) or T.emergency_on or T.word or T.t < self.next:
            return
        self.next = T.t + 4
        idle = [r for r in T.free(.25) if r.job is None or r.job_name in ("park", "charge") and r.sen["battery"] > .8]
        if len(idle) < 2:                                     # always keep one robot free for a guest
            return
        night = not 7 <= T.clock / 3600 < 20
        job = "rounds" if night else "lost"
        if T.clock - self.done.get(job, -1e9 if night else T.clock - EVERY[job] + 600) > EVERY[job] and not any(r.job_name == job for r in T.robots):
            self.done[job] = T.clock
            T.log.append((T.t, "autopilot", dict(job=job)))
            (T.do_rounds if night else T.do_lost)()
            return
        self.done.setdefault(job, T.clock - EVERY[job] + 600)      # the first search for lost things after ten minutes
        if night:
            return
        for stop in self.posts():
            if not any(r.job_name in ("host", "attend") and r.job_info.get("stop") == stop for r in T.robots):
                T.log.append((T.t, "autopilot", dict(job="host", stop=stop)))
                T.do_host(stop)
                return

    def posts(self):
        """The posts of the role, busiest area first (from the people the cameras have counted so far)."""
        T = self.team
        P = [s for s in T.role.get("posts", []) if s in T.site.stops]
        return sorted(P, key=lambda s: -T.busy.get(T.site.room_at(T.site.stops[s][:2]), 0))[:max(len(T.robots) - 2, 0)]
