"""Exact answers to plain sums, typed or spoken: "what is 2 + 2", "seven times eight", "15 percent of 80"."""
import ast
import operator
import re

NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
SAID = [(r"\bplus\b|\band\b(?= *\d)", "+"), (r"\bminus\b", "-"), (r"\btimes\b|\bmultiplied by\b|×|(?<=\d) *x *(?=\d)", "*"), (r"\bdivided by\b|÷|\bover\b", "/"), (r"\bto the power of\b|\^", "**"),
        (r"\bsquared\b", "**2"), (r"\bpercent of\b|% of\b", "/100*")]
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg}


def _value(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.UnaryOp):
        return OPS[type(n.op)](_value(n.operand))
    a, b = _value(n.left), _value(n.right)
    if isinstance(n.op, ast.Pow) and (abs(b) > 12 or abs(a) > 1000):
        raise ValueError("too big")
    return OPS[type(n.op)](a, b)


def calculate(text):
    """'What is 2 + 2?' or 'seven times eight' -> a sentence with the exact result. None when it is not a plain sum."""
    t = re.sub(r"^\W*(hey unison\W*)?(what(?:'s| is)|how much is|calculate|work out|tell me|can you (?:solve|calculate))\b|[?=,!]|\bplease\b", " ", text.lower())
    t = re.sub(r"\b(" + "|".join(NUM) + r")\b", lambda m: str(NUM[m[1]]), t)
    for a, b in SAID:
        t = re.sub(a, b, t)
    t = t.strip(" .")
    if not re.fullmatch(r"[\d\s.+\-*/()]+", t) or not re.search(r"\d\s*[+\-*/]+\s*[(\d-]", t):
        return None
    try:
        v = _value(ast.parse(t.strip(), mode="eval").body)
    except ZeroDivisionError:
        return "You cannot divide by zero."
    except Exception:
        return None
    r = round(v, 4)
    return f"{'That is about' if r != v else 'That is'} {int(r) if r == int(r) else r}."
