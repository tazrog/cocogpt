"""score.py NAME... -- marks brains with the exact simulator (train/sim.py), several at once.

known: every question of the facts, as written.  loose: 200 of them said less neatly.
refuse: 100 questions for other topics or about nothing at all.  wraps: sums that did not fit in
16 bits; they wrap here just as on the CoCo, and a few among a hundred thousand do no harm."""
import concurrent.futures as cf, os, random, sys
from topics import *
def mark(name):
    from lessons import Lessons, loosen, norm
    path = use(name)
    from sim import Sim
    s = Sim(path); L = Lessons(name); r = random.Random(77); bad = []; ok = n = 0
    for qs, a in L.facts:
        for q in qs:
            n += 1; g = s.ask(q); ok += g == a
            if g != a: bad.append(f"{q} -> {g}")
    lo = re = 0
    for _ in range(200):
        qs, a = r.choice(L.facts); lo += s.ask(norm(loosen(r, r.choice(qs)))[:60].strip()) == a
    k = 0
    while k < 100:
        q, a = L.sample(r)
        if a in L.idk: k += 1; re += s.ask(q) in L.idk
    return f"{name:8s} known {ok}/{n} = {100*ok/n:.1f}%  loose {lo/2:.0f}%  refuse {re}%  peak {s.peak} wraps {s.wraps}", bad
if __name__ == "__main__":
    v = "-v" in sys.argv; names = [a for a in sys.argv[1:] if a != "-v"] or [t.name for t in TOPICS[1:]]
    with cf.ProcessPoolExecutor(min(6, len(names))) as ex:
        for l, bad in ex.map(mark, names):
            print(l, flush=True)
            for b in bad[:None if v else 6]: print("     " + b)
