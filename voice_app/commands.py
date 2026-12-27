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
    m = re.match(FIND, t)
    if m and not place(m[1], stops) and not re.match(r"(way|out|someone|somebody|information)\b", m[1]):
        return dict(cmd="find", thing=re.sub(r" (please|for me|now)$", "", m[1]).strip())
    if re.search(r"\b(call|get|need|fetch) (me )?(a |some )?(volunteer|human|person|staff|help)\b", t):
        return dict(cmd="volunteer")
    if re.fullmatch(r"(please )?go (and )?(charge|home|back to your bay)( please)?", t):
        return dict(cmd="charge")
    return None
