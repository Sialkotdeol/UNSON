"""Answers from the role's facts file, and plain sums. It never moves a robot and never makes things up.
What it does not know may go to the language model, see chat.py.

Matching: compare the question with the example questions of every fact.
 - Voice app on: by meaning (small language model) and by letters together.
 - Voice app off: by letters only, which is simpler and misses more.
"""
import re
from collections import Counter
from math import log, sqrt
from pathlib import Path

import numpy as np
import yaml

from voice_app.calculator import calculate

ROLES = Path(__file__).resolve().parent.parent / "config/roles"
HEALTH = "hurt|pain(?:s|ful)?\\b|doctor|medicine|bleed|faint|dizzy|sick|ill(?:ness)?\\b|fever|injur|unwell|chest|breath|ambulance|allerg|burn|vomit|headache|tablet|collapsed|unconscious"
FIRST_AID = "I cannot give medical advice. I have called a volunteer. The first aid room is at the end of the corridor, on the left. In an emergency call 112."
UNKNOWN = "I do not know that. I am calling a volunteer to help you."
STOP = set("a an the is are do does did can could i you we me my to of in on at for and please tell there it this that be will would get go find want need show some something".split())


# Questions that no facts file knows. If a question is closer to these, it is not about a fact.
# GENERAL ones may go to the language model (chat.py). For LOCAL ones the robot says "I do not know": guessing would mislead a guest.
GENERAL = ["what is two plus two", "how high is that mountain", "what is the capital of Italy", "who wrote this famous book", "who invented the light bulb", "how many bones does a human have", "what is the melting point of iron",
           "why is grass green", "how does a computer work", "what is gravity", "who was the first man on the moon", "how far away is the sun", "what does this word mean", "how do you say hello in Spanish", "tell me a story",
           "tell me something funny", "sing a song", "what is love", "what is your favourite food", "do you have feelings", "what is artificial intelligence", "when did the second world war end", "which animal is the fastest",
           "what language do they speak in Brazil", "how do I learn programming", "what is the square root of nine", "how many hours are in a week", "good morning how are you", "thank you very much",
           "at what temperature does water freeze", "how much water is in the ocean",
           "who discovered electricity", "who was that famous king", "who sang that old song", "what is the money of England called", "what is an atom", "what is a volcano", "what is the opposite of big", "how do you spell a word",
           "how many people play in a football team", "what does a sensor do", "how does a robot see", "what is the difference between a frog and a toad", "is a whale a fish", "what is the chemical name of salt", "what is a verb"]
LOCAL = ["what is the weather like", "will it rain", "sports score football match", "who won the game", "who will be the next president", "politics news", "do my homework", "give me money", "train or bus timetable", "when does the bus leave",
         "how far is the city", "stock price", "how much does this cost", "what is the price of a sandwich", "book a hotel", "call a cab for me", "where is my teacher", "is the manager free", "which room is he in", "is there a gym or a pool",
         "where can I pray", "where can I buy a book", "what is the name of the speaker", "who is giving the talk", "what did I do last week", "do you remember me", "which movie should I watch tonight"]
# About this place, this day or the guest's own things: the language model must not guess
HERE = re.compile(r"\b(here|my|our|this|these|those|that (man|woman|person|boy|girl|guy|lady|room|door)|nearest|closest|nearby|the (building|hall|event|place|campus|office|department|manager|boss|dean|principal|guard|staff|canteen|programme|menu|desk)|wi-?fi|"
                  r"password|parking|tickets?|registration|speaker|sponsors?|organi[sz]ers?|entry fee|opening hours|lift|elevator|lost and found|cloakroom|prayer room|smoking|atm|(is|are) there (a|an|any)|any ?(place|where) to|"
                  r"do you (sell|have|offer|serve)|(made|created|built|owns) you|(which|what) room|in (his|her|their) (office|room|cabin)|last (train|bus|flight|metro)|where (can|do|should|did|is|are) (i|we|you|he|she|they)|professor|prof|mr|mrs|ms|miss)\b", re.I)
LIVE = re.compile(r"\b(today|tonight|tomorrow|yesterday|right now|latest|current(ly)?|this (week|month|year)|weather|forecast|outside|exchange rate|stock|price of|news|won the|last night|last week|election|win the|next (train|bus|flight|match))\b", re.I)
ASK = set("who what when where how which why time place".split())


def is_health(text):
    return bool(re.search(r"\b(" + HEALTH + ")", text.lower()))


def words_of(text):
    return [w for w in re.split(r"[^\w]+", text.lower().replace("-", "")) if w and w not in STOP]


def grams(text):
    c = Counter()
    for w in words_of(text):
        c["=" + w] += 2.0
        s = f"^{w}$"
        for n in (3, 4):
            for i in range(len(s) - n + 1):
                c[s[i:i + n]] += 1.0 / max(len(s) - n + 1, 1) * 1.5
    return c


class Brain:
    def __init__(self, role, meaning=None):
        self.role = yaml.safe_load((ROLES / f"{role}.yaml").read_text())
        self.items = [(k, grams(q)) for k, f in self.role["facts"].items() for q in f["q"]]
        df = Counter(g for _, c in self.items for g in c)
        n = len(self.items)
        self.idf = {g: log(1 + n / v) for g, v in df.items()}
        self.items = [(k, self._norm(c)) for k, c in self.items]
        self.meaning = meaning
        if meaning:
            pairs = [(k, q) for k, f in self.role["facts"].items() for q in f["q"]] + [("*general", q) for q in GENERAL] + [("*local", q) for q in LOCAL]
            self.known, self.vec = [k for k, _ in pairs], np.array([meaning(q) for _, q in pairs])

    def _norm(self, c):
        v = {g: x * self.idf.get(g, 4.5) for g, x in c.items()}
        s = sqrt(sum(x * x for x in v.values())) or 1
        return {g: x / s for g, x in v.items()}

    def _by_meaning(self, text, q):
        """Best fact and its score: closeness in meaning plus a little for the same letters. Last: is it more general than local?"""
        c, letters = self.vec @ self.meaning(text), Counter()
        for k, v in self.items:
            letters[k] = max(letters[k], sum(x * v.get(g, 0) for g, x in q.items()))
        score = {}
        for k, x in zip(self.known, c):
            score[k] = max(score.get(k, 0), float(x) + .1 * letters[k])
        k = max(score, key=score.get)
        return k, score[k], score["*general"] >= score["*local"]

    def answer(self, text):
        """Returns dict(text, kind, fact). kind: answer, health or unknown. general: the language model may try."""
        c = calculate(text)
        if c:
            return dict(text=c, kind="answer", fact="sum")
        if is_health(text):
            return dict(text=self.role["first_aid"]["en"] if "first_aid" in self.role else FIRST_AID, kind="health", fact="first_aid")
        q = self._norm(grams(text))
        if not re.search("[a-z]", text.lower()):                # English only
            return dict(text=UNKNOWN, kind="unknown", fact=None, score=0)
        if self.meaning:
            fact, best, general = self._by_meaning(text, q)
            if fact[0] == "*" or best < (.95 if LIVE.search(text) else .865):
                return dict(text=UNKNOWN, kind="unknown", fact=None, score=round(best, 2), general=general)
            return dict(text=self.role["facts"][fact]["a"]["en"], kind="answer", fact=fact, score=round(best, 2))
        main = [[f"^{w}$"[i:i + 4] for i in range(max(len(w) - 1, 1))] for w in words_of(text) if w not in ASK]
        best, fact = 0, None
        for k, v in self.items:
            s = sum(x * v.get(g, 0) for g, x in q.items())
            if s > .15 and main:                         # how many of the main words does this fact really know?
                known = sum(any(g in v for g in w) for w in main) / len(main)
                s *= known ** .8
            if s > best:
                best, fact = s, k
        if best < .27:
            return dict(text=UNKNOWN, kind="unknown", fact=None, score=round(best, 2))
        return dict(text=self.role["facts"][fact]["a"]["en"], kind="answer", fact=fact, score=round(best, 2))
