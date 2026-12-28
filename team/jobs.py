"""The jobs a robot can do, written as generators. Each yield waits for the next 20 ms step.

r is the robot (sensor data only), team is the team manager.
"""
import numpy as np

from robot.ears import bearing
from robot.robot import FOLD, wrap
from team.finder import SURE
from team.vision import alike

TEXT = {
    "follow": "Please follow me.",
    "waiting": "I am waiting for you. Please come with me.",
    "arrived": "We have arrived. Thank you!",
    "handover": "My battery is low. Please go on with my friend.",
    "coming": "Hello, you raised your hand. How can I help?",
    "delivery": "Your delivery is here. Please take it from the tray.",
    "queue": "Welcome! The queue is moving. Please keep to the left.",
    "exit": "Emergency. Please walk calmly to the exit. Follow the arrows.",
    "rate": "How was it? Please press a face.",
    "volunteer": "A volunteer is coming.",
}


def speak(r, team, key, **extra):
    r.say(TEXT[key], key=key)
    r.out[-1][1].update(extra)


# ---------- words ----------
def spell(r, team, slot, letters, back=.55, beside=()):
    """slot: where to stand (x, y, facing). letters: one or more letters to show in turn.
    beside: places of the neighbours that must be almost there first."""
    out = np.array([np.cos(slot[2]), np.sin(slot[2])])
    r.light, r.face = "amber", {"mode": "eyes"}
    r.in_line = None
    for _ in range(4):
        if (yield from r.goto(slot[:2] - out * back, tol=.06, speed=.53)) is False:
            return False
        end = r.t + 9
        while r.t < end and not all(any(np.hypot(*(m["p"][:2] - q[:2])) < .32 for m in r.mates.values()) for q in beside):
            yield
        if (yield from r.slide_in(slot, speed=.4)):
            break
    r.face, r.light = {"mode": "letter", "text": letters[0]}, "green"
    r.job_info["ready"], r.in_line = r.t, (.30 if back > .6 else .65, slot)
    while True:
        page = team.word_page()
        r.face = {"mode": "letter", "text": letters[page % len(letters)]}
        yield


# ---------- guiding ----------
def track_guest(r):
    """Follow the guest's legs in the LiDAR picture. Sets r.guest (place) and r.guest_t (when last seen)."""
    if r.scan_n == getattr(r, "_guest_scan", -1):
        return
    r._guest_scan = r.scan_n
    c = r.clusters()
    if len(c) and r.guest is not None:
        dt = r.t - r.guest_t
        d = np.hypot(*(c - r.guest - r.guest_v * min(dt, 1)).T)      # where the guest should be now
        k = int(d.argmin())
        if d[k] < .40 + .5 * min(dt, 1.5):
            if 0 < dt < 1:
                r.guest_v = .7 * r.guest_v + .3 * np.clip((c[k] - r.guest) / dt, -1.6, 1.6)
            r.guest, r.guest_t = c[k], r.t


def patient(r, seconds=2.5, near=1.7):
    """People who stay close to the robot, seen by the LiDAR. Somebody who waits next to a waiting robot is most likely its guest."""
    old, new = getattr(r, "_near", []), []
    if r.scan_n != getattr(r, "_near_scan", -1):
        r._near_scan = r.scan_n
        for q in r.clusters():
            if np.hypot(*(q - r.p[:2])) < near:
                since = [t for o, t, last in old if np.hypot(*(o - q)) < .35 and r.t - last < 1]
                new.append((q, min(since, default=r.t), r.t))
        r._near = new + [o for o in old if r.t - o[2] < 1 and all(np.hypot(*(o[0] - q[0])) > .35 for q in new)]
    return [q for q, t, last in r._near if r.t - t > seconds]


def looks(r, q):
    """The clothes of the person at place q, when the camera sees them now."""
    a = np.arctan2(*(q - r.p[:2])[::-1])
    c = [f for f in r.seen if r.seen_t > r.t - .6 and abs(wrap(r.p[2] + f["bearing"] - a)) < .12 and np.hypot(*(np.array(f["xy"]) - q)) < .8]
    return c[0].get("look") if c else None


def find_guest(r, seconds, near=2.6, around=None):
    """Look with the camera and the LiDAR for our guest. Returns True when found."""
    begin, end = r.t, r.t + seconds
    first = r.guest_look is None and around is None
    r.look = True
    turn = 0

    def take(q, look):
        r.guest, r.guest_v, r.guest_t, r.look = np.array(q), np.zeros(2), r.t, False
        r.guest_look = look if r.guest_look is None else r.guest_look
        return True
    while r.t < end:
        front = [q for q in r.clusters() for x, y in r.to_robot(q) if .35 < np.hypot(x, y) < 1.7 and abs(np.arctan2(y, x)) < .5]
        if first and front:                                    # the person who stands in front of the robot asked for the trip
            q = min(front, key=lambda q: np.hypot(*(r.to_robot(q)[0] - [1.2, 0])))
            look = looks(r, q)
            if look is not None or r.t - begin > 2:
                return take(q, look)
        elif r.seen_t > r.t - .6 and r.t - begin > (1 if first else 0):
            o = r.p[:2] if around is None else around
            c = [(np.array(f["xy"]), f.get("look")) for f in r.seen]
            c = [(q, k) for q, k in c if np.hypot(*(q - r.p[:2])) < near + .6 and np.hypot(*(q - o)) < near and alike(k, r.guest_look) > .6]      # other clothes: not our guest
            if c:
                return take(*min(c, key=lambda c: np.hypot(*(c[0] - o)) + 3 * (1 - alike(c[1], r.guest_look))))
        if not first:                                          # someone right next to us is too tall for the picture, but the LiDAR sees the legs
            c = [q for q in patient(r) if alike(looks(r, q), r.guest_look) > .45]
            if c:
                return take(min(c, key=lambda q: np.hypot(*(q - r.p[:2]))), None)
        turn += 1
        if turn % 170 == 0 and around is None:
            yield from r.turn_to(wrap(r.p[2] + 1.4), tol=.1, limit=2)
        yield
    r.look = False
    return False


def lead(r, team, goal, silent=False):
    """Lead the guest to goal. Slows, waits, calls and looks round. Returns 'ok', 'lost' or False."""
    G = team.cfg["guest"]
    speed = team.cfg["speed"]["guide"]
    state = {"called": r.t, "wait": False}

    def keep():
        track_guest(r)
        patient(r)
        gap = np.hypot(*(r.guest - r.p[:2]))
        lost = r.t - r.guest_t
        state["wait"] = lost > 2.0 or gap > G["behind"] + (0 if state["wait"] else .7)
        if state["wait"]:
            return 0.0
        slow = 1.0
        if r.job_info.get("swap"):                             # a team mate is coming to take over: go slower, and stand still when it is near
            helper = next((q for q in team.robots if q.job_name == "take_over" and q.job_info["old"] == r.i), None)
            slow = 0.0 if helper and np.hypot(*(helper.p[:2] - r.p[:2])) < 4 else .5
        pace = float(np.clip(1.35 - .45 * max(gap - 1.3, 0), .4, 1.0))
        if "lead" in r.policies:
            pace = r.policies["lead"](gap, r.loc.v, pace)
        return slow * pace
    go = r.goto(goal[:2], speed=speed, tol=.25, yaw=None, keep=keep, patience=120)
    r.light = "green"
    waited = checked = 0.0
    while True:
        try:
            next(go)
        except StopIteration as e:
            return "ok" if e.value else False
        if state["wait"]:
            if waited == 0:
                waited = r.t
            r.light = "amber"
            r.face = {"mode": "wait"}
            if r.t - state["called"] > 7:
                state["called"] = r.t
                speak(r, team, "waiting")
            if r.t - r.guest_t > 2.0 or r.t - max(waited, checked) > 6:      # legs lost, or are these the legs of somebody else? Turn round and use the camera
                checked = r.t
                d = r.guest - r.p[:2]
                yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.1, limit=3)
                last = r.guest.copy()
                found = yield from find_guest(r, 4, near=3.6, around=last)
                if not found:
                    found = yield from find_guest(r, 9, near=4.5)
                checked = r.t
                if not found and r.t - waited > G["lost_seconds"]:
                    return "lost"
        elif waited:
            waited = 0.0
            r.light = "green"
        if not state["wait"]:
            r.face = {"mode": "guide", "text": team.stop_name(r.job_info.get("stop", "")), "arrow": 0}
        yield


def meet(r, team, start, silent):
    """Go to the pick-up place, greet and find the guest with the camera."""
    S = team.site.stops[start] if isinstance(start, str) else start
    if (yield from r.goto(S[:2], tol=.2, yaw=S[2] if len(S) > 2 else None)) is False:
        return False
    r.light = "amber"
    found = yield from find_guest(r, 25)
    if not found:
        return False
    d = r.guest - r.p[:2]
    yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.12, limit=3)
    yield from wave(r)
    speak(r, team, "follow", silent=silent)
    yield from r.wait(1.2)
    return True


def wave(r):
    r.face = {"mode": "happy"}
    for k in range(70):
        r.arms = np.array([*FOLD[:2], -1.65, -.75 + .35 * np.sin(k * .28)]) if k < 60 else FOLD.copy()
        yield
    r.arms = FOLD.copy()


def guide(r, team, start, stop, silent=False, guest=None, look=None, stops=None, first=0):
    """Guide a guest to one stop, or to several with an explanation at each (a tour)."""
    r.quiet = silent
    try:
        if guest is None:
            if (yield from meet(r, team, start, silent)) is False:
                r.tell("alert", text=f"{r.name} found no guest at {team.stop_name(start) if isinstance(start, str) else 'the meeting place'}")
                return False
        else:                                              # taking over from a team mate
            r.guest, r.guest_t, r.guest_look = np.array(guest), r.t, look
        for k, s in list(enumerate(stops or [stop]))[first:]:
            r.job_info.update(stop=s, leg=k)
            result = yield from lead(r, team, team.site.stops[s], silent)
            if result == "lost":
                r.tell("alert", text=f"{r.name} lost the guest on the way to {team.stop_name(s)}", at=r.p[:2].tolist())
                r.tell("guest_lost")
                return False
            if result is False:
                return False
            if stops:
                d = r.guest - r.p[:2]
                yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.1, limit=3)
                text = team.role["tour"].get(s, {}).get("en", team.stop_name(s))
                r.say(text)
                r.face = {"mode": "caption", "text": text}
                yield from r.wait(min(3 + len(text) * .045, 8))
                if k < len(stops) - 1:
                    speak(r, team, "follow")
                    yield from r.wait(.8)
        d = r.guest - r.p[:2]
        yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.1, limit=3)
        speak(r, team, "arrived")
        r.face = {"mode": "happy"}
        r.job_info["arrived"] = True
        yield from r.wait(2.5)
        r.face, r.light = {"mode": "rate"}, "amber"                # the guest may press a happy or a sad face
        speak(r, team, "rate")
        end = r.t + 8
        while r.t < end and "rated" not in r.job_info:
            yield
        if "rated" in r.job_info:
            r.face = {"mode": "caption", "text": "Thank you!"}
            yield from r.wait(1)
        return True
    finally:
        r.quiet, r.look, r.arms = team.quiet, False, FOLD.copy()
        r.guest_look = None                                # forget the guest


def take_over(r, team, old):
    """Drive to a team mate that is guiding, take its guest and go on."""
    q = team.robots[old]
    while True:
        go = r.goto(q.p[:2].copy(), tol=1.2)
        aim = q.p[:2].copy()
        done = False
        while np.hypot(*(q.p[:2] - aim)) < .6:
            try:
                next(go)
            except StopIteration as e:
                done = e.value
                break
            yield
        if done:
            break
        if done is None:
            return False
        yield
    return True


# ---------- talking, hosting, seeing ----------
def host(r, team, stop, until=None):
    """Stand at a stop and be ready for questions."""
    S = team.site.stops[stop]
    if (yield from r.goto(S[:2], tol=.15, yaw=S[2])) is False:
        return False
    r.face = {"mode": "ask"}
    r.look = "slow"
    while until is None or r.t < until:
        yield
        if r.sen["loud"] > .2:                             # someone calls from the side or from behind
            yield from listen(r, team)
            yield from r.wait(8)
            yield from r.turn_to(S[2])
        if r.job_info.get("answer_until", 0) < r.t and r.face["mode"] != "ask":
            r.face, r.light = {"mode": "ask"}, "green"


def listen(r, team):
    """Turn to the person who speaks. Two microphones cannot tell front from back, so: listen, turn a little, listen again."""
    r.face, r.light = {"mode": "wait"}, "amber"
    hear = lambda: float(np.median([bearing(r.ears()) for _ in range(5)]))
    ways = lambda: (lambda a, b: (a + b, a + np.pi - b))(r.p[2], hear())       # the two directions it may come from
    first = ways()
    yield from r.turn_to(wrap(r.p[2] + (.6 if np.sin(first[0] - r.p[2]) >= 0 else -.6)), tol=.08, limit=2)
    yield from r.wait(.2)
    if r.sen["loud"] > .1:
        first = [min(ways(), key=lambda b: min(abs(wrap(a - b)) for a in first))]
    yield from r.turn_to(wrap(first[0]), tol=.05, limit=4)
    yield from r.wait(.2)
    if r.sen["loud"] > .1:                                 # it is sharpest straight ahead: correct once more
        yield from r.turn_to(wrap(r.p[2] + hear()), tol=.05, limit=2)
    r.job_info["heard"] = r.t
    r.face, r.light = {"mode": "ask"}, "green"
    return True


def help_person(r, team, xy):
    """Go to someone who raised a hand."""
    r.face = {"mode": "happy"}
    d = np.array(xy) - r.p[:2]
    n = np.hypot(*d)
    if n > 1.1:
        a = np.arctan2(-d[1], -d[0]) + np.linspace(0, 2 * np.pi, 16, endpoint=False)      # places around the person: the nearest one with enough room
        ring = np.array(xy) + .95 * np.c_[np.cos(a), np.sin(a)]
        room = [r.grid.clear[tuple(np.clip((p / r.grid.res).round().astype(int), 0, np.array(r.grid.shape) - 1))] for p in ring]
        spot = min(range(16), key=lambda k: (room[k] < .38, min(k, 16 - k)))
        if (yield from r.goto(ring[spot], tol=.25)) is False:
            return False
    d = np.array(xy) - r.p[:2]
    yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.1)
    speak(r, team, "coming")
    r.job_info["reached"] = r.t
    r.face, r.light = {"mode": "ask"}, "amber"
    yield from r.wait(12)
    return True


def attend(r, team, stop, offset, key, seconds):
    """Go near a stop and tell people something (food court queue)."""
    S = team.site.stops[stop]
    if (yield from r.goto(S[:2] + np.array(offset), tol=.2, yaw=S[2])) is False:
        return False
    end = r.t + seconds
    while r.t < end:
        speak(r, team, key)
        r.face = {"mode": "caption", "text": TEXT[key]}
        r.look = "slow"
        yield from r.wait(10)
    return True


# ---------- arms and tray ----------
def billboard(r, team, a, b):
    r.face = {"mode": "busy"}
    if not (yield from r.pick_board(a)):
        r.tell("alert", text=f"{r.name} could not pick up the billboard")
        return False
    r.job_info["carrying"] = True
    r.safety.gentle = True                                 # the board pulls the robot forward
    S = team.site.stands[b]
    mid = S[:2] + np.array([np.cos(S[2]), np.sin(S[2])]) * 1.1
    yield from r.goto(mid, speed=team.cfg["speed"]["carry"], tol=.1, yaw=S[2])      # show it to the people first
    r.face = {"mode": "happy"}
    yield from r.wait(3)
    ok = yield from r.place_board(b)
    r.job_info["carrying"] = r.safety.gentle = False
    if not ok:
        r.tell("alert", text=f"{r.name} could not put the billboard down")
    return ok


def deliver(r, team, start, stop):
    r.face = {"mode": "busy"}
    r.safety.gentle = True
    try:
        S, T = team.site.stops[start], team.site.stops[stop]
        if (yield from r.goto(S[:2], tol=.15, yaw=S[2])) is False:
            return False
        r.tell("load")
        yield from r.wait(3)
        r.job_info["loaded"] = True
        if (yield from r.goto(T[:2], speed=.25, tol=.2)) is False:
            return False
        speak(r, team, "delivery")
        r.face, r.light = {"mode": "happy"}, "amber"
        r.job_info["at_goal"] = r.t
        yield from r.wait(5)
        r.tell("unload")
        yield from r.wait(1)
        return True
    finally:
        r.safety.gentle = False


def survey(r, team, kind, rect):
    """Drive up and down a room and take a reading twice a second."""
    x0, y0, x1, y1 = rect
    lines, up, y = [], True, y0
    while y <= y1 + .01:
        row = [(x, y) for x in np.linspace(x0, x1, max(int((x1 - x0) / 1.2), 1) + 1)]      # many small steps, so furniture hides only a small part
        lines += row if up else row[::-1]
        up, y = not up, y + .8
    r.face = {"mode": "busy"}
    r.job_info["sampling"] = kind
    for q in lines:
        if team.site_free(q):
            yield from r.goto(np.array(q), tol=.3, patience=14)
    return True


# ---------- rounds and emergencies ----------
def left_alone(r, known, told):
    """Something the LiDAR sees that is not on the floor plan, not wide, and stays in place. known: place -> first time seen."""
    P = r.strangers()
    for c in r.clusters():
        if np.hypot(*(c - r.p[:2])) > 3 or any(np.hypot(*(c - o)) < 1 for o in told) or np.ptp(P[np.hypot(*(P - c).T) < .6], axis=0).max() > .75:
            continue
        old = next((k for k in known if np.hypot(k[0] - c[0], k[1] - c[1]) < .25), None)
        if old is None:
            known[tuple(c)] = r.t
        elif r.t - known[old] > 1.5:
            return c
    return None


def inspect(r, q):
    """Go closer, take pictures, and report it if no person stands beside it."""
    r.light = "amber"
    d = q - r.p[:2]
    n = np.hypot(*d)
    if n > 1.6:
        yield from r.goto(q - d / n * 1.35, tol=.2, patience=10)
    d = q - r.p[:2]
    yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.08, limit=4)
    r.look, begin, person, looks, last = True, r.t, False, 0, 0
    while looks < 3 and r.t < begin + 6:
        if r.seen_t > max(begin + .2, last):
            looks, last = looks + 1, r.seen_t
            person |= any(np.hypot(*(np.array(f["xy"]) - q)) < 1.3 for f in r.seen)
        yield
    here = np.hypot(*(r.clusters() - q).T)
    if looks and not person and here.size and here.min() < .3:
        r.tell("report", what="something was left behind", at=q.tolist(), lost=True)
        yield from r.wait(1)
    r.look, r.light = "slow", "green"


def rounds(r, team, route, lost=False):
    """Follow a route. Report people and things that block the way, with a picture. lost: look for forgotten things instead."""
    r.look = "slow"
    r.job_info["rounds"] = True
    told, known, scan = [], {}, 0
    try:
        for s in route:
            go = r.goto(team.site.stops[s][:2], speed=.4, tol=.4)
            while True:
                if lost and r.scan_n != scan:
                    scan = r.scan_n
                    q = left_alone(r, known, told)
                    if q is not None:
                        told.append(q)
                        yield from inspect(r, q)
                        go = r.goto(team.site.stops[s][:2], speed=.4, tol=.4)
                try:
                    next(go)
                except StopIteration as e:
                    if e.value is False:
                        r.tell("report", what=f"way to {team.stop_name(s)} is blocked", at=r.p[:2].tolist())
                    break
                for f in r.seen if r.t - r.seen_t < .1 and not lost else []:
                    q = np.array(f["xy"])
                    if f["score"] > .5 and all(np.hypot(*(q - o)) > 1.5 for o in told):
                        told.append(q)
                        r.tell("report", what="person", at=q.tolist())
                yield
        return True
    finally:
        r.look = False


def seek(r, team, thing):
    """Go round the building, look for one thing by name with the object finder, and report where it is."""
    r.face, r.seeking = {"mode": "caption", "text": f"Looking for: {thing}"}, thing
    old, tries = None, []
    try:
        for s in team.site.d["rounds"]:
            go, turns, still = r.goto(team.site.stops[s][:2], speed=.4, tol=.4), 0, 0
            while turns < 4:
                a = r.sought
                if a is not None and a is not old:
                    old = a
                    q = np.array(a["xy"])
                    if a["score"] > SURE and all(np.hypot(*(q - o)) > .9 for o in tries):      # it may be there: go closer and look again
                        d = q - r.p[:2]
                        n = np.hypot(*d)
                        if n > 1.7:
                            yield from r.goto(q - d / n * 1.4, tol=.2, patience=14)
                        yield from r.turn_to(np.arctan2(*(q - r.p[:2])[::-1]), tol=.08, limit=4)
                        r.sought, end = None, r.t + 9
                        yield from r.wait(.5)
                        while r.t < end and (r.sought is None or r.sought["t"] < end - 8.6):
                            yield
                        b = r.sought
                        if b is not None and b["score"] > SURE and abs(b["bearing"]) < .5:
                            r.tell("report", what=f"I found this: {thing}", at=b["xy"], lost=True)
                            r.face = {"mode": "caption", "text": f"I found it: {thing}"}
                            yield from r.wait(4)
                            return True
                        tries.append(q)
                        go = r.goto(team.site.stops[s][:2], speed=.4, tol=.4)
                if go is not None:
                    try:
                        next(go)
                    except StopIteration:
                        go, still = None, r.t
                elif r.t - still > 3.5:                    # at a stop: look in four directions
                    turns += 1
                    yield from r.turn_to(wrap(r.p[2] + np.pi / 2), tol=.1, limit=3)
                    still = r.t
                yield
        r.tell("alert", text=f"{r.name} looked everywhere on the route and did not find: {thing}")
        return False
    finally:
        r.seeking = None


def emergency(r, team, spots):
    """Stand clear of the path and point to the nearest open exit, and repeat the message. If a spot cannot be reached, try the next."""
    r.light = "amber"
    def place():
        for s in spots:                                    # face the people who come
            if (yield from r.goto(np.array(s[:2]), tol=.2, yaw=wrap(team.exit_direction(s) + np.pi), patience=21)):
                return
    go, spoken = place(), -9
    while True:
        try:
            next(go)
        except StopIteration:
            r.job_info["placed"] = True
        yield
        if r.t - spoken < 5:
            continue
        spoken = r.t                                       # the arrow shows from the first second, also while driving
        d = team.exit_direction(r.p[:2])
        r.face = {"mode": "arrow", "angle": float(wrap(d - r.p[2])), "text": TEXT["exit"]}
        speak(r, team, "exit")


def go_to(r, team, xy, yaw=None):
    return (yield from r.goto(np.array(xy), tol=.12, yaw=yaw))
