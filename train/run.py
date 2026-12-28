"""./unison.sh train            train all four skills, then compare them with the normal code (about 40 minutes)
./unison.sh train crowd 300  train one skill for 300 seconds
./unison.sh train compare    only compare"""
import json
import os
import sys
import time
from multiprocessing import Pool

from common.site import ROOT

SECONDS = {"crowd": 900, "dock": 300, "stand": 300, "lead": 240}
OUT = ROOT / "results/training"
MODES = ("", "alone", "together")               # normal code, trained AI without the check, both side by side


def fit(copies=(256, 512, 1024, 2048)):
    """How many copies are fastest on this graphics card."""
    import numpy as np
    from train.envs import TASKS
    out = {}
    for n in copies:
        try:
            e = TASKS["dock"](n, 0)
            a = np.zeros((n, 2))
            e.step(a)
            t = time.time()
            for _ in range(20):
                e.step(a)
            out[n] = round(20 * n / (time.time() - t))
        except Exception as x:                               # out of graphics memory
            print(n, "copies do not fit:", str(x)[:80])
            break
    json.dump(out, open(OUT / "copies.json", "w"))
    print("steps per second by number of copies:", out, flush=True)


def practise(names, seconds=None):
    from train.envs import TASKS
    from train.ppo import train
    for k in names:
        train(k, TASKS[k](1024 if k != "crowd" else 768, 11), seconds or SECONDS[k], OUT)


def compare(names, n=100):
    from train.compare import one, table
    old = json.load(open(OUT / "compare.json")) if (OUT / "compare.json").is_file() else {}
    todo = [(s, k, ai) for s in names for k in range(n) for ai in MODES]
    with Pool(int(os.environ.get("PROCS", 4)), maxtasksperchild=20) as ex:
        res = ex.map(one, todo, chunksize=1)
    for s in names:
        old[s] = {ai or "normal": table([r for t, r in zip(todo, res) if t[0] == s and t[2] == ai]) for ai in MODES}
        print(s, old[s], flush=True)
    json.dump(old, open(OUT / "compare.json", "w"), indent=1)


def report():
    """Learning curves and the comparison, for people."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    font = lambda s: ImageFont.truetype(str(ROOT / "web/fonts/NotoSans-Bold.ttf"), s)
    data = [json.load(open(p)) for p in sorted(OUT.glob("*.json")) if p.stem in SECONDS]
    im = Image.new("RGB", (1200, 330 * ((len(data) + 1) // 2) + 20), "#FFFDF7")
    d = ImageDraw.Draw(im)
    for j, q in enumerate(data):
        x0, y0, w, h, c = 70 + j % 2 * 590, 60 + j // 2 * 330, 480, 210, q["curve"]
        d.text((x0, y0 - 44), f"{q['task']}: success while practising", font=font(20), fill="#0E3B43")
        for g in (0, .25, .5, .75, 1):
            d.line([(x0, y0 + h * (1 - g)), (x0 + w, y0 + h * (1 - g))], fill="#d9d5c8")
            d.text((x0 - 48, y0 + h * (1 - g) - 10), f"{g:.0%}", font=font(14), fill="#0E3B43")
        top = max(c[-1][1], 1)
        d.line([(x0 + w * p[1] / top, y0 + h * (1 - p[2])) for p in c], fill="#1F7A7A", width=3)
        d.text((x0 + w - 180, y0 + h + 8), f"{top / 1e6:.1f} million steps", font=font(14), fill="#0E3B43")
    im.save(OUT / "curves.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    a = sys.argv[1:]
    names = [k for k in SECONDS if k in a] or list(SECONDS)
    if "compare" not in a:
        fit() if len(names) > 1 else None
        practise(names, next((int(x) for x in a if x.isdigit()), None))
    compare(names)
    report()
