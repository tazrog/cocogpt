"""sim.py -- the Nano network in plain integers, exactly as cocogptn.asm does it. Remembers the chat, as it does."""
import os, sys, numpy as np, tok
from export import ints, B
T = 176; EXP = np.array([int(255 * np.exp(-i / 8) + .5) for i in range(64)], np.int64); ROOM = 46
class Sim:
    def __init__(s, path=None): s.d = ints(path or B + "/nano_model.pt"); s.t = tok.Tok(); s.wraps = s.peak = 0; s.reset()
    def reset(s): s.pos = 0; s.K = np.zeros((2, 5, T, 8), np.int64); s.V = np.zeros((2, 5, T, 8), np.int64)
    def w16(s, a): s.peak = max(s.peak, int(abs(a).max())); s.wraps += int((abs(a) > 32767).sum()); return (a + 32768) % 65536 - 32768
    def lin(s, wb, x, sh=6): return np.clip(s.w16(wb[0] @ x + wb[1] + (1 << sh >> 1)) >> sh, *((-128, 127) if sh == 6 else (-64, 63)))
    def step(s, t, want=True):
        p = s.pos; sat = lambda a: np.clip(a, -128, 127); x = sat(s.d["e"][t] + s.d["p"][p]); e = s.t.expert[t]
        for l, K, V in zip(s.d["layers"], s.K, s.V):
            q = s.lin(l["q"], x, 7).reshape(5, 8); K[:, p] = s.lin(l["k"], x, 7).reshape(5, 8); V[:, p] = s.lin(l["v"], x).reshape(5, 8); y = []
            for h in range(5):
                sc = K[h, :p + 1] @ q[h]; i = (sc.max() - sc) >> 5; w = np.where(i < 64, EXP[np.minimum(i, 63)], 0)
                R = min(65535, (2**24 - 1) // int(w.sum())); y.append((((w * R) >> 16) @ V[h, :p + 1] + 128) >> 8)
            x = sat(x + s.lin(l["o"], np.concatenate(y))); x = sat(x + s.lin(l["f2"][e], np.maximum(0, s.lin(l["f1"][e], x))))
        s.pos += 1; return s.w16(s.d["e"] @ x + s.d["hb"]) if want else None
    def ask(s, q, rng=None):
        """the next line of the conversation; rng None: always the likeliest piece"""
        ts = ([1] + s.t.enc(q))[:43] + [2]; s.forgot = s.pos + len(ts) + ROOM > T
        if s.forgot: s.pos = 0
        for t in ts: s.lg = s.step(t, t == 2)
        out = []
        while True:
            i = (s.lg.max() - s.lg) >> 6; w = np.where(i < 24, EXP[np.minimum(i, 63)], 0)
            t = int(s.lg.argmax()) if rng is None else int(rng.choice(len(w), p=w / w.sum()))
            if t < 3 or s.pos >= T: return s.t.dec(out).strip()
            out.append(t); s.lg = s.step(t)
CHATS = [["HELLO", "MY NAME IS ROGER", "TELL ME A JOKE", "ANOTHER ONE", "WHAT IS MY NAME"],
         ["I LIVE IN OHIO", "WHAT IS THE CAPITAL OF OHIO", "WHAT IS THE CAPITAL OF FRANCE", "WHERE DO I LIVE"],
         ["WHAT IS MY NAME", "I AM ZORBAX", "WHAT IS 7+8", "WHAT IS 6 TIMES 7", "WHO AM I"],
         ["MY DOG IS CALLED REX", "TELL ME A STORY ABOUT A DRAGON", "WHAT IS MY PET CALLED", "THANKS"],
         # wordings that are not in the lessons:
         ["GOOD DAY TO YOU", "GIVE ME A JOKE", "I NEED A STORY ABOUT A ROBOT", "PLEASE TELL ME A GOOD JOKE"],
         ["WHAT CPU IS INSIDE YOU", "WHAT SORT OF COMPUTER IS THIS", "HOW CAN I CLEAR THE SCREEN", "WHAT IS QUANTUM MECHANICS"],
         ["WHO IS THE PRESIDENT", "HOW LONG IS A RIVER", "DO YOU LIKE BANANAS", "WHICH CITY IS CAPITAL OF JAPAN"],
         ["WHAT NOISE WOULD A PIG MAKE", "WHAT IS THE PLANET MARS LIKE", "SO WHO ARE YOU REALLY", "I FEEL VERY SAD TODAY"]]
if __name__ == "__main__":
    s = Sim(sys.argv[1] if len(sys.argv) > 1 else None); g = np.random.default_rng(0)
    for c in CHATS:
        s.reset(); print("--")
        for q in c: print(f"  {q:34s} | {s.ask(q, g)}")
    print("peak", s.peak, "wraps", s.wraps)
