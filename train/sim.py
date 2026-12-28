"""sim.py -- the network in plain integers, exactly as src/cocogpt.asm does it.
`python sim.py [model.pt]` asks it some questions."""
import os, sys, numpy as np, tok
from export import ints, B
EXP = np.array([int(255 * np.exp(-i / 8) + .5) for i in range(64)] , np.int64)
class Sim:
    def __init__(s, path=None): s.d = ints(path or os.path.join(B, "model.pt")); s.t = tok.Tok(); s.wraps = 0; s.peak = 0; s.reset()
    def reset(s): s.pos = 0; s.K = [np.zeros((4, 64, 8), np.int64) for _ in range(2)]; s.V = [np.zeros((4, 64, 8), np.int64) for _ in range(2)]
    def w16(s, a):
        s.peak = max(s.peak, int(abs(a).max())); s.wraps += int((abs(a) > 32767).sum()); return (a + 32768) % 65536 - 32768
    def lin(s, wb, x, sh=6): return np.clip(s.w16(wb[0] @ x + wb[1] + (1 << sh >> 1)) >> sh, *((-128, 127) if sh == 6 else (-64, 63)))
    def step(s, t):
        p = s.pos; sat = lambda a: np.clip(a, -128, 127); x = sat(s.d["e"][t] + s.d["p"][p])
        for l, K, V in zip(s.d["layers"], s.K, s.V):
            q = s.lin(l["q"], x, 7).reshape(4, 8); K[:, p] = s.lin(l["k"], x, 7).reshape(4, 8); V[:, p] = s.lin(l["v"], x).reshape(4, 8)
            y = []
            for h in range(4):
                sc = K[h, :p + 1] @ q[h]; i = (sc.max() - sc) >> 5
                w = np.where(i < 64, EXP[np.minimum(i, 63)], 0); R = min(65535, (2**24 - 1) // int(w.sum()))
                y.append((((w * R) >> 16) @ V[h, :p + 1] + 128) >> 8)
            x = sat(x + s.lin(l["o"], np.concatenate(y))); hid = np.maximum(0, s.lin(l["f1"], x)); x = sat(x + s.lin(l["f2"], hid))
        s.pos += 1; s.x = x; return s.w16(s.d["e"] @ x + s.d["hb"])
    def ask(s, q, rng=None, trace=None):
        """rng None: always the likeliest piece"""
        s.reset(); lg = None
        for t in ([1] + s.t.enc(q))[:34] + [2]: lg = s.step(t)
        out = []
        while True:
            if trace is not None: trace.append(lg)
            i = (lg.max() - lg) >> 6; w = np.where(i < 24, EXP[np.minimum(i, 63)], 0)
            t = int(lg.argmax()) if rng is None else int(rng.choice(256, p=w / w.sum()))
            if t == 0 or s.pos >= 64: break
            out.append(t); lg = s.step(t)
        return s.t.dec(out).strip()
if __name__ == "__main__":
    import random, corpus
    s = Sim(sys.argv[1] if len(sys.argv) > 1 else None); g = np.random.default_rng(0)
    for q in ["HELLO", "WHAT IS YOUR NAME", "MY NAME IS BOB", "I AM ROGER", "TELL ME A STORY", "TELL ME A STORY ABOUT A DRAGON", "WRITE A STORY ABOUT A FROG",
              "WHAT IS 2+3", "7 PLUS 8", "9-4", "WHAT IS 6 PLUS 6", "TELL ME A JOKE", "DO YOU LIKE PIZZA", "I LOVE MUSIC",
              # wordings that are not in the corpus:
              "HOW ARE YOU FEELING TODAY", "SO WHO ARE YOU REALLY", "PLEASE TELL ME A GOOD JOKE", "I FEEL VERY SAD TODAY",
              "WHO IS THE PRESIDENT", "WHAT CPU IS INSIDE YOU", "CAN YOU TELL ME A STORY ABOUT A CAT", "WHAT IS QUANTUM MECHANICS",
              "ARE YOU A REAL PERSON", "DO YOU LIKE BANANAS",
              "GOOD DAY TO YOU", "DO YOU KNOW MY NAME", "WHAT SORT OF COMPUTER IS THIS", "GIVE ME A JOKE", "I NEED A STORY ABOUT A ROBOT", "HOW LONG IS A RIVER",
              "WHAT IS THE COCO 3", "WHAT DOES POKE DO", "WHAT IS OS9", "WHO WROTE COLOR BASIC", "HOW MANY COLORS DOES THE COCO HAVE",
              # and CoCo questions in unseen wordings:
              "SO WHAT IS THE GIME CHIP FOR", "WHEN WAS THE COCO 2 MADE", "HOW CAN I CLEAR THE SCREEN", "WHAT DOES THE SAM CHIP DO", "TELL ME ABOUT THE RAINBOW MAGAZINE"]:
        print(f"{q:38s} | {s.ask(q, g)}")
    r = random.Random(999); ok = n = 0
    for a in range(10):
        for b in range(10):
            for op in "+-":
                if op == "-" and b > a: continue
                n += 1; ok += s.ask(f"WHAT IS {a}{op}{b}").endswith(f"IS {a+b if op=='+' else a-b}.")
    print(f"arithmetic {ok}/{n}   peak accumulator {s.peak}, wraps {s.wraps}")
