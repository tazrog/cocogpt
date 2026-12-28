"""score.py [model.pt] -- marks the Nano brain: known questions, sums, recall within a chat, overflow. About a minute."""
import random, sys, numpy as np, lessons, corpus
from sim import Sim
s = Sim(sys.argv[1] if len(sys.argv) > 1 else None)
def mark(name, items):
    ok = 0; bad = []
    for before, q, ans in items:
        s.reset()
        for b in before: s.ask(b)
        a = s.ask(q); g = a in ans if isinstance(ans, list) else a == ans; ok += g
        if not g: bad.append(f"{' / '.join(before + [q])} -> {a}")
    print(f"{name:22s} {ok}/{len(items)}"); [print("     ", b) for b in bad[:6]]
r = random.Random(77)
mark("chat and CoCo", [([], q, a) for qs, a in lessons.QA for q in qs])
mark("capitals", [([], "WHAT IS THE CAPITAL OF " + c, f"THE CAPITAL OF {c} IS {k}.") for c, k in lessons.CAPITAL])
mark("what is", [([], "WHAT IS " + k, d) for k, d in lessons.WHATIS] + [([], q, a) for qs, a in lessons.EXACT for q in qs[:1]])
mark("opposites, sounds", [([], "WHAT IS THE OPPOSITE OF " + a, f"THE OPPOSITE OF {a} IS {b}.") for a, b in lessons.OPP] + [([], f"WHAT DOES A {a} SAY", f"A {a} SAYS {b}.") for a, b in lessons.SOUND])
mark("sums", [([], f"WHAT IS {a}+{b}", f"{a} + {b} IS {a+b}.") for a in range(0, 13, 2) for b in range(13)] + [([], f"{a} TIMES {b}", f"{a} TIMES {b} IS {a*b}.") for a in range(11) for b in range(1, 11, 2)])
fill = ["TELL ME A JOKE", "WHAT IS THE CAPITAL OF PERU", "WHAT IS 3+4", "HOW ARE YOU"]
mark("remembers known names", [([f"MY NAME IS {n}", r.choice(fill)], "WHAT IS MY NAME", f"YOUR NAME IS {n}.") for n in corpus.NAMES])
new = ["GERTRUDE", "OTTO", "WINSTON", "PRIYA", "HIRO", "OLGA", "DMITRI", "FATIMA", "CLYDE", "BEATRIX", "ZORBAX", "MILO"]
mark("remembers new names", [([f"MY NAME IS {n}", r.choice(fill)], "WHAT IS MY NAME", f"YOUR NAME IS {n}.") for n in new])
mark("remembers home, color", [([f"I LIVE IN {h}", r.choice(fill)], "WHERE DO I LIVE", f"YOU LIVE IN {h}.") for h in lessons.HOMES[::4]] + [([f"MY FAVORITE COLOR IS {c}", r.choice(fill)], "WHAT IS MY FAVORITE COLOR", f"YOU LIKE {c}.") for c in corpus.COLORS])
print("peak", s.peak, "wraps", s.wraps)
