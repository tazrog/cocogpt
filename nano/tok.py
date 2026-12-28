"""tok.py -- 512 word pieces by BPE, applied by greedy longest match. Pieces 0-2
are unused, Q (a question starts, so an answer ends) and A."""
import collections, json, os, random
HERE = os.path.dirname(os.path.abspath(__file__)); VOCAB = os.path.join(HERE, "vocab.json"); NV = 512; NEXP = 6

def build():
    import lessons
    r = random.Random(0); words = collections.Counter()
    for _ in range(40000):
        for qa in lessons.dialogue(r):
            for s in qa:
                for w in s.split(" "): words[" " + w] += 1
    base = sorted(set("".join(words)) | set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-. "))
    p = ["<END>", "<Q>", "<A>"] + base; ws = {w: list(w) for w in words}
    while len(p) < NV:
        c = collections.Counter()
        for w, x in ws.items():
            for a, b in zip(x, x[1:]):
                if not (b[0].isdigit() and a.strip()): c[a, b] += words[w]
        a, b = c.most_common(1)[0][0]
        if a + b not in p: p.append(a + b)
        for w, x in ws.items():
            if len(x) < 2: continue
            i, o = 0, []
            while i < len(x):
                if i + 1 < len(x) and x[i] == a and x[i+1] == b: o.append(a + b); i += 2
                else: o.append(x[i]); i += 1
            ws[w] = o
    json.dump({"pieces": p}, open(VOCAB, "w"), indent=0)
    # which expert reads which piece: about equal traffic for each
    t = Tok(); f = collections.Counter()
    for w, n in words.items():
        for i in t.enc(w[1:]): f[i] += n
    f[1] = f[2] = sum(words.values()) // 8; load = [0] * NEXP; ex = [0] * NV
    for i in sorted(range(NV), key=lambda i: -f[i]): k = load.index(min(load)); ex[i] = k; load[k] += f[i] + 1
    json.dump({"pieces": p, "expert": ex}, open(VOCAB, "w"), indent=0); print("expert load", load)

class Tok:
    def __init__(self):
        d = json.load(open(VOCAB)); self.p = d["pieces"]; self.expert = d.get("expert")
        self.ix = {s: i for i, s in enumerate(self.p) if i > 2}; self.m = max(map(len, self.ix))
    def enc(self, s):
        s = " " + s; o = []; i = 0
        while i < len(s):
            for n in range(min(self.m, len(s) - i), 0, -1):
                t = self.ix.get(s[i:i+n])
                if t is not None: o.append(t); i += n; break
            else: raise ValueError(s)
        return o
    def dec(self, t): return "".join(self.p[i] for i in t if i > 2)
if __name__ == "__main__":
    build(); t = Tok(); print(len(t.p), "pieces", sum(len(x) for x in t.p[3:]), "letters, longest", t.m); print(t.p[60:])
