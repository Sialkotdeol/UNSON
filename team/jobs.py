"""The jobs a robot can do, written as generators. Each yield waits for the next 20 ms step.

r is the robot (sensor data only), team is the team manager.
"""
import numpy as np

from common.site import rot
from robot.robot import wrap

TEXT = {
    "follow": {"en": "Please follow me.", "hi": "कृपया मेरे साथ आइए।", "pa": "ਕਿਰਪਾ ਕਰਕੇ ਮੇਰੇ ਨਾਲ ਆਓ।"},
    "waiting": {"en": "I am waiting for you. Please come with me.", "hi": "मैं आपका इंतज़ार कर रहा हूँ। कृपया मेरे साथ आइए।", "pa": "ਮੈਂ ਤੁਹਾਡੀ ਉਡੀਕ ਕਰ ਰਿਹਾ ਹਾਂ। ਕਿਰਪਾ ਕਰਕੇ ਮੇਰੇ ਨਾਲ ਆਓ।"},
    "arrived": {"en": "We have arrived. Thank you!", "hi": "हम पहुँच गए हैं। धन्यवाद!", "pa": "ਅਸੀਂ ਪਹੁੰਚ ਗਏ ਹਾਂ। ਧੰਨਵਾਦ!"},
    "handover": {"en": "My battery is low. Please go on with my friend.", "hi": "मेरी बैटरी कम है। कृपया मेरे साथी के साथ जाइए।", "pa": "ਮੇਰੀ ਬੈਟਰੀ ਘੱਟ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਮੇਰੇ ਸਾਥੀ ਨਾਲ ਜਾਓ।"},
    "coming": {"en": "Hello, you raised your hand. How can I help?", "hi": "नमस्ते, आपने हाथ उठाया। मैं क्या मदद करूँ?", "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਤੁਸੀਂ ਹੱਥ ਚੁੱਕਿਆ। ਮੈਂ ਕੀ ਮਦਦ ਕਰਾਂ?"},
    "delivery": {"en": "Your delivery is here. Please take it from the tray.", "hi": "आपका सामान आ गया है। कृपया ट्रे से ले लीजिए।", "pa": "ਤੁਹਾਡਾ ਸਮਾਨ ਆ ਗਿਆ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਟਰੇ ਤੋਂ ਲੈ ਲਓ।"},
    "queue": {"en": "Welcome! The queue is moving. Please keep to the left.", "hi": "स्वागत है! कतार चल रही है। कृपया बाईं ओर रहें।", "pa": "ਜੀ ਆਇਆਂ ਨੂੰ! ਕਤਾਰ ਚੱਲ ਰਹੀ ਹੈ। ਕਿਰਪਾ ਕਰਕੇ ਖੱਬੇ ਪਾਸੇ ਰਹੋ।"},
    "exit": {"en": "Emergency. Please walk calmly to the exit. Follow the arrows.", "hi": "आपातकाल। कृपया शांति से निकास की ओर चलें। तीरों का पालन करें।", "pa": "ਐਮਰਜੈਂਸੀ। ਕਿਰਪਾ ਕਰਕੇ ਸ਼ਾਂਤੀ ਨਾਲ ਨਿਕਾਸ ਵੱਲ ਚੱਲੋ। ਤੀਰਾਂ ਦੇ ਪਿੱਛੇ ਜਾਓ।"},
    "volunteer": {"en": "A volunteer is coming.", "hi": "स्वयंसेवक आ रहे हैं।", "pa": "ਵਲੰਟੀਅਰ ਆ ਰਿਹਾ ਹੈ।"},
}


def speak(r, team, key, lang=None, **extra):
    lang = lang or r.job_info.get("lang") or team.lang
    r.say(TEXT[key][lang], lang, key)
    r.out[-1][1].update(extra)


# ---------- words ----------
def spell(r, team, slot, letters, back=.55):
    """slot: where to stand (x, y, facing). letters: one or more letters to show in turn."""
    out = np.array([np.cos(slot[2]), np.sin(slot[2])])
    r.light, r.face = "amber", {"mode": "eyes"}
    r.in_line = None
    for _ in range(4):
        if (yield from r.goto(slot[:2] - out * back, tol=.06)) is False:
            return False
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
        d = np.hypot(*(c - r.guest).T)
        k = int(d.argmin())
        if d[k] < .45 + .5 * min(r.t - r.guest_t, 1.5):
            r.guest, r.guest_t = c[k], r.t


def find_guest(r, seconds, near=2.6, around=None):
    """Look with the camera for a person close by. Returns True when found."""
    begin, end = r.t, r.t + seconds
    r.look = True
    turn = 0
    while r.t < end:
        if r.seen_t > r.t - .6:
            c = [np.array(f["xy"]) for f in r.seen]
            o = r.p[:2] if around is None else around
            c = [q for q in c if np.hypot(*(q - r.p[:2])) < near + .6 and np.hypot(*(q - o)) < near]
            if c:
                r.guest = min(c, key=lambda q: np.hypot(*(q - o)))
                r.guest_t = r.t
                r.look = False
                return True
        if r.t - begin > 2.5:                              # someone right in front is too tall for the picture: use the legs in the LiDAR
            c = [q for q in r.clusters() for x, y in r.to_robot(q) if .35 < np.hypot(x, y) < 1.35 and abs(np.arctan2(y, x)) < 1.2]
            if c:
                r.guest, r.guest_t, r.look = min(c, key=lambda q: np.hypot(*(q - r.p[:2]))), r.t, False
                return True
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
        gap = np.hypot(*(r.guest - r.p[:2]))
        lost = r.t - r.guest_t
        state["wait"] = lost > 2.0 or gap > G["behind"] + (0 if state["wait"] else .7)
        if state["wait"]:
            return 0.0
        slow = 1.0
        if r.job_info.get("swap"):                             # a team mate is coming to take over: go slower, and stand still when it is near
            helper = next((q for q in team.robots if q.job_name == "take_over" and q.job_info["old"] == r.i), None)
            slow = 0.0 if helper and np.hypot(*(helper.p[:2] - r.p[:2])) < 4 else .5
        if "lead" in r.policies:
            return slow * r.policies["lead"](gap, r.loc.v)
        return slow * float(np.clip(1.35 - .45 * max(gap - 1.3, 0), .4, 1.0))
    go = r.goto(goal[:2], speed=speed, tol=.25, yaw=None, keep=keep, patience=120)
    r.light = "green"
    waited = 0.0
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
            if r.t - r.guest_t > 2.0:                      # legs lost: turn round and use the camera
                d = r.guest - r.p[:2]
                yield from r.turn_to(np.arctan2(d[1], d[0]), tol=.1, limit=3)
                last = r.guest.copy()
                found = yield from find_guest(r, 4, near=3.6, around=last)
                if not found:
                    found = yield from find_guest(r, 4, near=3.0)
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
        r.arms = np.array([0, 0, -1.65, -.75 + .35 * np.sin(k * .28)]) if k < 60 else np.zeros(4)
        yield
    r.arms = np.zeros(4)


def guide(r, team, start, stop, silent=False, guest=None, stops=None, first=0):
    """Guide a guest to one stop, or to several with an explanation at each (a tour)."""
    r.quiet = silent
    try:
        if guest is None:
            if (yield from meet(r, team, start, silent)) is False:
                r.tell("alert", text=f"{r.name} found no guest at {team.stop_name(start) if isinstance(start, str) else 'the meeting place'}")
                return False
        else:                                              # taking over from a team mate
            r.guest, r.guest_t = np.array(guest), r.t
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
                lang = r.job_info.get("lang") or team.lang
                text = team.role["tour"].get(s, {}).get(lang, team.stop_name(s))
                r.say(text, lang)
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
        return True
    finally:
        r.quiet, r.look, r.arms = team.quiet, False, np.zeros(4)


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
        if r.job_info.get("answer_until", 0) < r.t and r.face["mode"] != "ask":
            r.face, r.light = {"mode": "ask"}, "green"


def help_person(r, team, xy):
    """Go to someone who raised a hand."""
    r.face = {"mode": "happy"}
    d = np.array(xy) - r.p[:2]
    n = np.hypot(*d)
    if n > 1.1:
        if (yield from r.goto(np.array(xy) - d / n * .95, tol=.25)) is False:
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
        r.face = {"mode": "caption", "text": TEXT[key][team.lang]}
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
def rounds(r, team, route):
    """Follow a route at night. Report people and things that block the way, with a picture."""
    r.look = "slow"
    r.job_info["rounds"] = True
    told = []
    try:
        for s in route:
            go = r.goto(team.site.stops[s][:2], speed=.4, tol=.4)
            while True:
                try:
                    next(go)
                except StopIteration as e:
                    if e.value is False:
                        r.tell("report", what=f"way to {team.stop_name(s)} is blocked", at=r.p[:2].tolist())
                    break
                for f in r.seen if r.t - r.seen_t < .1 else []:
                    q = np.array(f["xy"])
                    if f["score"] > .5 and all(np.hypot(*(q - o)) > 1.5 for o in told):
                        told.append(q)
                        r.tell("report", what="person", at=q.tolist())
                yield
        return True
    finally:
        r.look = False


def emergency(r, team, spot, facing):
    """Stand clear of the path and point to the nearest open exit, in three languages."""
    r.light = "amber"
    go, k, spoken = r.goto(np.array(spot[:2]), tol=.2, yaw=facing), 0, -9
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
        r.face = {"mode": "arrow", "angle": float(wrap(d - r.p[2])), "text": TEXT["exit"][("en", "hi", "pa")[k % 3]]}
        lang = ("en", "hi", "pa")[k % 3]
        speak(r, team, "exit", lang)
        k += 1


def go_to(r, team, xy, yaw=None):
    return (yield from r.goto(np.array(xy), tol=.12, yaw=yaw))
