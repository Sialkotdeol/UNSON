"""Answers from the role's facts file only. It never moves a robot and never makes things up.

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

ROLES = Path(__file__).resolve().parent.parent / "config/roles"
LANGS = ("en", "hi", "pa")
HEALTH = {"en": "hurt|pain|doctor|medicine|bleed|faint|dizzy|sick|ill|fever|injur|unwell|chest|breath|ambulance|allerg|burn|vomit|headache|tablet|collapsed|unconscious",
          "hi": "दर्द|दवा|डॉक्टर|डॉक्टर|खून|चक्कर|बीमार|बुखार|चोट|बेहोश|साँस|सांस|एम्बुलेंस|उल्टी|घायल|तबीयत",
          "pa": "ਦਰਦ|ਦਵਾਈ|ਡਾਕਟਰ|ਖੂਨ|ਚੱਕਰ|ਬਿਮਾਰ|ਬੁਖਾਰ|ਸੱਟ|ਬੇਹੋਸ਼|ਸਾਹ|ਐਂਬੂਲੈਂਸ|ਉਲਟੀ|ਜ਼ਖ਼ਮੀ|ਤਬੀਅਤ"}
FIRST_AID = {"en": "I cannot give medical advice. I have called a volunteer. The first aid room is at the end of the corridor, on the left. In an emergency call 112.",
             "hi": "मैं चिकित्सा सलाह नहीं दे सकता। मैंने स्वयंसेवक को बुला लिया है। प्राथमिक चिकित्सा कक्ष गलियारे के अंत में बाईं ओर है। आपात स्थिति में 112 पर कॉल करें।",
             "pa": "ਮੈਂ ਡਾਕਟਰੀ ਸਲਾਹ ਨਹੀਂ ਦੇ ਸਕਦਾ। ਮੈਂ ਵਲੰਟੀਅਰ ਨੂੰ ਬੁਲਾ ਲਿਆ ਹੈ। ਫਸਟ ਏਡ ਕਮਰਾ ਗਲਿਆਰੇ ਦੇ ਅਖੀਰ ਵਿੱਚ ਖੱਬੇ ਪਾਸੇ ਹੈ। ਐਮਰਜੈਂਸੀ ਵਿੱਚ 112 ਤੇ ਕਾਲ ਕਰੋ।"}
UNKNOWN = {"en": "I do not know that. I am calling a volunteer to help you.",
           "hi": "मुझे यह नहीं पता। मैं आपकी मदद के लिए स्वयंसेवक को बुला रहा हूँ।",
           "pa": "ਮੈਨੂੰ ਇਹ ਨਹੀਂ ਪਤਾ। ਮੈਂ ਤੁਹਾਡੀ ਮਦਦ ਲਈ ਵਲੰਟੀਅਰ ਨੂੰ ਬੁਲਾ ਰਿਹਾ ਹਾਂ।"}
STOP = set("a an the is are do does did can could i you we me my to of in on at for and please tell there it this that be will would get go find want need show some something "
           "है हैं का की के में से को क्या मुझे मैं हूँ यह वह और कृपया बताइए ਹੈ ਹਨ ਦਾ ਦੀ ਦੇ ਵਿੱਚ ਤੋਂ ਨੂੰ ਕੀ ਮੈਨੂੰ ਮੈਂ ਹਾਂ ਇਹ ਉਹ ਅਤੇ ਕਿਰਪਾ".split())


# Things people ask that no facts file knows. If a question is closer to these, the robot says "I do not know".
OFF_TOPIC = ["what is the weather like", "will it rain", "sports score football match", "who is the president", "politics news", "tell me a story", "sing a song", "what is two plus two", "do my homework",
             "give me money", "train or bus timetable", "how far is the city", "what is love", "stock price", "book a hotel", "मौसम कैसा है", "क्रिकेट का स्कोर", "गाना सुनाओ", "ट्रेन कब आएगी", "ਮੌਸਮ ਕਿਵੇਂ ਹੈ", "ਕ੍ਰਿਕਟ ਦਾ ਸਕੋਰ", "ਗਾਣਾ ਸੁਣਾਓ", "ਬੱਸ ਕਦੋਂ ਆਵੇਗੀ"]
ASK = set("who what when where how which why कहाँ क्या कब कौन कैसे किधर कितने ਕਿੱਥੇ ਕੀ ਕਦੋਂ ਕੌਣ ਕਿਵੇਂ ਕਿੱਧਰ ਕਿੰਨੇ time place".split())


def words_of(text):
    return [w for w in re.split(r"[^\w\u0900-\u097F\u0A00-\u0A7F]+", text.lower().replace("-", "")) if w and w not in STOP]


def language(text):
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "pa" if re.search(r"[\u0A00-\u0A7F]", text) else "en"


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
            pairs = [(k, q) for k, f in self.role["facts"].items() for q in f["q"]] + [(None, q) for q in OFF_TOPIC]
            self.known, self.vec = [k for k, _ in pairs], np.array([meaning(q) for _, q in pairs])

    def _norm(self, c):
        v = {g: x * self.idf.get(g, 4.5) for g, x in c.items()}
        s = sqrt(sum(x * x for x in v.values())) or 1
        return {g: x / s for g, x in v.items()}

    def _by_meaning(self, text, q):
        """Best fact and its score: closeness in meaning plus a little for the same letters."""
        c, letters = self.vec @ self.meaning(text), Counter()
        for k, v in self.items:
            letters[k] = max(letters[k], sum(x * v.get(g, 0) for g, x in q.items()))
        score = {}
        for k, x in zip(self.known, c):
            score[k] = max(score.get(k, 0), float(x) + .1 * letters[k])
        k = max(score, key=score.get)
        return k, score[k]

    def answer(self, text, lang=None):
        """Returns dict(text, lang, kind, fact). kind: answer, health or unknown."""
        lang = lang or language(text)
        if any(re.search((r"\b(" + p + ")") if k == "en" else p, text.lower()) for k, p in HEALTH.items()):
            return dict(text=self.role.get("first_aid", FIRST_AID)[lang], lang=lang, kind="health", fact="first_aid")
        q = self._norm(grams(text))
        if self.meaning:
            fact, best = self._by_meaning(text, q)
            if fact is None or best < .865:
                return dict(text=UNKNOWN[lang], lang=lang, kind="unknown", fact=None, score=round(best, 2))
            return dict(text=self.role["facts"][fact]["a"][lang], lang=lang, kind="answer", fact=fact, score=round(best, 2))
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
            return dict(text=UNKNOWN[lang], lang=lang, kind="unknown", fact=None, score=round(best, 2))
        return dict(text=self.role["facts"][fact]["a"][lang], lang=lang, kind="answer", fact=fact, score=round(best, 2))
