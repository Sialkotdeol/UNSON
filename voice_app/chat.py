"""Answers general questions that no facts file knows, with Qwen2.5 on this laptop (port 8002).
It only talks. It must not guess about the building, live news or health: those stay "I do not know" or the first-aid answer."""
import json
import urllib.request
from datetime import date

from voice_app.brain import HERE, LIVE

URL = "http://127.0.0.1:8002"
RULES = """You are a UNISON robot, a friendly small helper. You drive on wheels, see with a camera and a LiDAR, and work in a team of five robots in India. Today is {day}. The time is {clock}.
Answer the guest's general question in one or two short, simple sentences. Be correct. Do not use lists or symbols.
First choose the topic:
"here": it is about this building, this event, its rooms, people, prices or services, or about the guest's own things.
"live": it needs news, weather, scores, prices or timetables. You have no internet.
"health": illness, injury, medicine or danger.
"unsure": you are not sure of the answer, or it is rude or harmful.
"general": school knowledge, science, history, geography, language, jokes, small talk, or a question about you as a robot.
You cannot order, book, call or remember anything."""
SHAPE = {"type": "object", "properties": {"topic": {"enum": ["here", "live", "health", "unsure", "general"]}, "answer": {"type": "string", "maxLength": 260}}, "required": ["topic", "answer"], "additionalProperties": False}


def ready():
    try:
        return urllib.request.urlopen(URL + "/health", timeout=.5).status == 200
    except OSError:
        return False


def general(text, clock, timeout=20):
    """Qwen's answer, or None when it should not or cannot answer."""
    if HERE.search(text) or LIVE.search(text):
        return None
    body = dict(messages=[dict(role="system", content=RULES.format(day=date.today().strftime("%A, %d %B %Y"), clock=clock)), dict(role="user", content=text)], temperature=0, max_tokens=110,
                response_format=dict(type="json_schema", json_schema=dict(name="reply", schema=SHAPE)))
    try:
        q = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        d = json.loads(json.load(urllib.request.urlopen(q, timeout=timeout))["choices"][0]["message"]["content"])
    except (OSError, ValueError, KeyError):
        return None
    a = " ".join(d["answer"].split())
    return a if d["topic"] == "general" and a and a[-1] not in ",:;" and not a.startswith(("I'm sorry", "I am sorry", "I don't know", "I do not know")) else None
