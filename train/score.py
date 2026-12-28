"""score.py [model.pt] -- how many of the corpus's fixed questions get a right answer, and any overflow."""
import sys, corpus
from sim import Sim
s = Sim(sys.argv[1] if len(sys.argv) > 1 else None)
for name, l in (("general", corpus.QA), ("coco", corpus.COCO)):
    n = ok = 0; bad = []
    for qs, ans in l:
        for q in qs:
            n += 1; a = s.ask(q); g = a in ans; ok += g
            if not g: bad.append(f"{q} -> {a}")
    print(f"{name} {ok}/{n}"); print("\n".join("   " + b for b in bad[:12]))
print("peak", s.peak, "wraps", s.wraps)
