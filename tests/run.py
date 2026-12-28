"""All tests without a window: ./unison.sh test        (about 30 minutes)
                               ./unison.sh test quick  (a few of each, about 5 minutes)
Writes results/report.md, results/summary.json and a picture of every failure."""
import json
import os
import shutil
import sys
import time
from multiprocessing import Pool

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[v] = "1"
os.environ["MUJOCO_GL"] = "egl"
import numpy as np

from common.site import ROOT
from tests import scenarios as S

OUT = ROOT / "results"
# name, test function, trials, trials that must pass (goals from the brief), first argument, how to say the numbers
SUITES = [
    ("One long run of 30 minutes", "soak", 1, 1, (), "distance_m"),
    ("The day show", "day_show", 3, 3, (), "minutes"),
    ("Full day, 6 simulated hours", "full_day", 1, 1, (), "four_on_duty"),
    ("Form words in 30 s", "words", 20, 20, (), "seconds"),
    ("Guide a guest 10 to 20 m", "guide", 50, 45, (), "seconds"),
    *[(f"Stop in time: {k}", "hard", 20, 20, (k,), None) for k in S.HARD],
    ("Dock in a charging bay", "docking", 50, 50, (), "seconds"),
    ("Move the billboard", "billboard", 30, 30, (), "off_mm"),
    ("Deliver without dropping", "delivery", 12, 12, (), "seconds"),
    ("Cover for a low robot", "cover", 6, 6, (), "seconds"),
    ("Re-form a word when one robot fails", "robot_lost", 5, 5, (), "seconds"),
    ("1, 5 and 7 robots", "team_size", 3, 3, (), "seconds"),
    ("Change roles, files only", "role_change", 8, 8, (), "seconds"),
    ("Tour and silent library helper", "tour", 6, 6, (), "seconds"),
    ("See a raised hand or a queue", "seeing", 10, 10, (), "seconds"),
    ("Night rounds", "rounds", 5, 5, (), "seconds"),
    ("Emergency mode", "emergency", 6, 6, (), "arrows_after_s"),
    ("Lost and found", "lost", 6, 5, (), "seconds"),
    ("Find a named thing with the camera", "find", 6, 5, (), "seconds"),
    ("Guide by a spoken wish", "spoken", 8, 7, (), "seconds"),
    ("Follow directions with a floor plan", "directions", 9, 8, (True,), "drove_m"),
    ("Follow directions without a floor plan", "directions", 9, 7, (False,), "drove_m"),
    ("Autopilot finds its own work", "autopilot", 4, 4, (), None),
    ("Low sensor broken: camera backup", "backup", 20, 18, (), "seconds"),
    ("Turn to the person who speaks", "speaker", 20, 18, (), "degrees_off"),
    ("Room survey", "survey", 3, 3, (), "floor_covered"),
    ("Clip-on modules", "modules", 3, 3, (), None),
]

HEAVY = ("find", "directions", "lost", "autopilot")            # these load the object finder, about 2 GB per worker


def picture(R, path):
    """The end of a failed trial, seen from above."""
    import mujoco
    from PIL import Image
    c = mujoco.MjvCamera()
    p = R.world.truth(0)
    c.lookat[:], c.distance, c.elevation, c.azimuth = [p[0], p[1], .2], 5, -50, np.degrees(p[2]) + 40
    with mujoco.Renderer(R.world.m, 480, 854) as g:
        g.update_scene(R.world.d, c)
        Image.fromarray(g.render()).save(path, quality=85)


def job(a):
    name, f, extra, k = a
    t, R = time.time(), None
    try:
        d, R = getattr(S, f)(*extra, k)
    except Exception:
        import traceback
        d = dict(ok=False, why="CRASH " + traceback.format_exc()[-500:])
    if not d["ok"] and R is not None:
        n = f"{f}_{'_'.join(map(str, extra))}_{k}.jpg".replace(" ", "-")
        picture(R, OUT / "failures" / n)
        d["picture"] = f"failures/{n}"
    d.update(k=k, wall=round(time.time() - t, 1))
    return name, d


def main(quick, only):
    shutil.rmtree(OUT / "failures", ignore_errors=True)          # pictures made by the last run
    (OUT / "failures").mkdir(parents=True)
    t0, res = time.time(), {}
    suites = [s for s in SUITES if not only or any(o in s[1] or o in s[0].lower() for o in only)]
    todo = [(n, f, e, k) for n, f, c, _, e, _ in suites for k in range(min(c, 2) if quick else c) if not (quick and f in ("soak", "full_day"))]
    rows = []
    for name, f in (("Answer questions", S.answers), ("General questions, nothing invented", S.general)):
        if only and not any(o in name.lower() for o in only):
            continue
        d, _ = f()
        extra = f", {d['invented']} invented" if "invented" in d else ""
        rows.append(dict(name=name, ok=d["ok"], result=f"{d['right']} of {d['asked']} right{extra}, slowest {d['slowest_s'] * 1000:.0f} ms", fails=[dict(k=0, why=d["why"])] if d["wrong"] else []))
    i, procs = 0, int(os.environ.get("PROCS", 6))
    for part, m in (([q for q in todo if q[1] not in HEAVY], procs), ([q for q in todo if q[1] in HEAVY], min(procs, 2))):      # one after the other: both at once need too much memory
        with Pool(m, maxtasksperchild=3) as ex:                                 # fresh workers now and then keep the memory free
            for n, d in ex.imap_unordered(job, part):
                res.setdefault(n, []).append(d)
                i += 1
                print(f"{i}/{len(todo)} {'ok  ' if d['ok'] else 'FAIL'} {n} #{d['k']} {'' if d['ok'] else d['why'][:160]}", flush=True)
    for n, f, c, need, e, key in suites:
        r = sorted(res.get(n, []), key=lambda d: d["k"])
        if not r:
            continue
        good = sum(d["ok"] for d in r)
        v = [d[key] for d in r if d.get(key) is not None] if key else []
        text = f"{good} of {len(r)}" + (f" ({key.replace('_', ' ')}: middle {np.median(v):.4g}, worst {(min if key in ('floor_covered', 'four_on_duty', 'distance_m') else max)(v):.4g})" if v else "")
        rows.append(dict(name=n, ok=bool(good >= (need if len(r) == c else len(r))), result=text, fails=[d for d in r if not d["ok"]]))
    json.dump(res, open(OUT / "trials.json", "w"), default=float, indent=0)
    when = time.strftime("%d %B %Y, %H:%M") + (" (quick)" if quick else "")
    json.dump(dict(when=when, rows=[{"name": r["name"], "pass": bool(r["ok"]), "result": r["result"]} for r in rows]), open(OUT / "summary.json", "w"), indent=1)
    L = [f"# UNISON test report", "", f"{when}. {sum(r['ok'] for r in rows)} of {len(rows)} goals reached. The run took {(time.time() - t0) / 60:.0f} minutes.", "",
         "The robots use only their simulated sensors. The true positions are used only for scoring.", "", "| Test | Goal reached | Result |", "|---|---|---|"]
    L += [f"| {r['name']} | {'yes' if r['ok'] else '**no**'} | {r['result']} |" for r in rows]
    L += ["", "## Every failure", ""]
    for r in rows:
        for d in r["fails"]:
            L.append(f"- **{r['name']} #{d['k']}**: {str(d['why'])[:600]}" + (f" ([picture]({d['picture']}))" if "picture" in d else ""))
    (OUT / "report.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:8 + len(rows)]))


if __name__ == "__main__":
    a = sys.argv[1:]
    main("quick" in a, [x for x in a if x != "quick"])
