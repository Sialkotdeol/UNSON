"""Turns a spoken or typed sentence into one of a few fixed commands. No language model decides how a robot moves."""
import re

ALSO = {"washrooms": "washroom toilet toilets bathroom restroom restrooms loo", "food_court": "canteen cafeteria food lunch", "water": "drinking water|water fountain", "help_desk": "information desk|reception|information|help desk",
        "exit_a": "exit|way out", "first_aid": "first aid room|first aid", "lab": "robotics lab|laboratory", "auditorium": "main hall|keynote", "issue_desk": "issue desk|counter"}
WAKE = re.compile(r"^\W*(hey|hi|hello|ok|okay)?\W*(unison|union|unisson|uni son)\b\W*", re.I)
GO = r"(take|guide|lead|bring|walk|escort) (me|us)|show (me|us) the way|(want|need|like) to go|let'?s go"
FIND = r"(?:please |can you |could you |help me )*(?:find|look for|search for|i(?: have|'ve)? lost|have you seen)\s+(?:a |an |the |my |our )?([a-z][a-z \-]{2,40})"


def awake(text):
    """Is the sentence meant for the robots? It must start with the team's name."""
    return bool(WAKE.match(text))


def place(text, stops):
    """The longest place name in the sentence."""
    names = [(n.strip(), s) for s in stops for n in [s.replace("_", " "), *(ALSO.get(s, "").split("|") if "|" in ALSO.get(s, "") else ALSO.get(s, "").split())] if n]
    hit = [(len(n), s) for n, s in names if re.search(rf"\b{re.escape(n)}\b", text)]
    return max(hit)[1] if hit else None


def directions(t, stops):
    """'go past the bench, turn left and stop at the green plant' -> [("past", "bench"), ("left", ""), ("to", "green plant")]"""
    if not re.match(r"(please |can you |could you )*(go|drive|move|walk|head|turn)\b", t) or re.search(r"\b(charge|home|your bay)\b", t):
        return None
    out = []
    t = re.sub(r"\buntil (you|we) (see|reach|find)\b", "and to", t)
    for p in re.split(r"\b(?:and then|then|and)\b|,", t):
        p = p.strip()
        m = re.search(r"\bturn (left|right|around|back)\b|\b(?:go|head|drive) (left|right|back)\b", p)
        if m:
            w = m[1] or m[2]
            out.append(("back" if w in ("around", "back") else w, ""))
        m = re.search(r"\b(past|to|at|towards?|near|next to|by|behind|through|around|find|reach)\s+(?:the |a |an |that |my )?([a-z][a-z \-]{2,40})$", re.sub(r"\bturn (left|right|around|back)( at)?\b", r"at", p) if m else p)
        if m:
            name = re.sub(r" (please|now|for me)$", "", m[2]).strip()
            out.append(("past" if m[1] in ("past", "by", "through", "around") else "to", place(name, stops) or name))
        elif not out or p and not re.search(r"\b(left|right|back|around|stop|wait)\b", p):
            return None
    return out if any(w for _, w in out) else None


def parse(text, stops):
    """Returns dict(cmd=...) or None when it is just a question."""
    t = re.sub(r"[^\w' \-]+", " ", WAKE.sub("", text).lower())
    t = " ".join(t.split())
    if re.fullmatch(r"(please )?(stop|halt|freeze|stand still)( now| please| there| moving)*", t):
        return dict(cmd="stop")
    if re.search(GO, t):
        s = place(t, stops)
        return dict(cmd="guide", stop=s) if s else None
    if re.search(r"\b(give (me|us) a tour|start (a |the )?tour|show (me|us) around)\b", t):
        return dict(cmd="tour")
    s = directions(t, stops)
    if s:
        return dict(cmd="walk", steps=s)
    m = re.match(FIND, t)
    if m and not place(m[1], stops) and not re.match(r"(way|out|someone|somebody|information)\b", m[1]):
        return dict(cmd="find", thing=re.sub(r" (please|for me|now)$", "", m[1]).strip())
    if re.search(r"\b(call|get|need|fetch) (me )?(a |some )?(volunteer|human|person|staff|help)\b", t):
        return dict(cmd="volunteer")
    if re.fullmatch(r"(please )?go (and )?(charge|home|back to your bay)( please)?", t):
        return dict(cmd="charge")
    return None
