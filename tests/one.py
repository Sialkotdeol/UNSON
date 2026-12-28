"""Run a few trials of one test in parallel: python -m tests.one NAME FROM TO [hard test name]"""
import os
import sys
import time

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[v] = "1"                # one core per trial, so that trials can share the laptop
from multiprocessing import Pool

from tests import scenarios as S


def job(a):
    name, k, extra = a
    t = time.time()
    try:
        d, _ = getattr(S, name)(*extra, k)
    except Exception as e:
        import traceback
        d = dict(ok=False, why="CRASH " + traceback.format_exc()[-600:])
    d["wall"] = round(time.time() - t, 1)
    return d


if __name__ == "__main__":
    name, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    kinds = [[k] for k in (S.HARD if sys.argv[4:] == ["all"] else [" ".join(sys.argv[4:])])] if name == "hard" else [[]]
    todo = [(name, k, e) for e in kinds for k in range(a, b)]
    with Pool(int(os.environ.get("PROCS", 4)), maxtasksperchild=3) as ex:        # fresh workers keep the memory free
        for q, d in zip(todo, ex.imap(job, todo)):
            print(*q[2], q[1], d, flush=True)
