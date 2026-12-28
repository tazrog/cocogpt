"""tok.py -- 256 word pieces, learned by BPE, applied by greedy longest match
(which is all the CoCo has to do). Pieces 0-2 are END, Q and A."""
import collections, json, os, random
HERE = os.path.dirname(os.path.abspath(__file__))
VOCAB = os.path.join(HERE, "vocab.json")
END, Q, A = 0, 1, 2

def build(seed=0, n=60000):
    import corpus
    r = random.Random(seed); words = collections.Counter()
    for _ in range(n):
        for s in corpus.sample(r):
            for w in s.split(" "): words[" " + w] += 1
    base = sorted(set("".join(words)) | set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-. "))
    pieces = ["<END>", "<Q>", "<A>"] + base
    ws = {w: list(w) for w in words}
    while len(pieces) < 256:
        c = collections.Counter()
        for w, p in ws.items():
            for a, b in zip(p, p[1:]):
                if not (b[0].isdigit() and len(a.strip())): c[a, b] += words[w]
        a, b = c.most_common(1)[0][0]
        if a + b not in pieces: pieces.append(a + b)
        for w, p in ws.items():
            i, o = 0, []
            while i < len(p):
                if i + 1 < len(p) and p[i] == a and p[i+1] == b: o.append(a + b); i += 2
                else: o.append(p[i]); i += 1
            ws[w] = o
    json.dump(pieces, open(VOCAB, "w"), indent=0)

class Tok:
    def __init__(self):
        self.p = json.load(open(VOCAB)); self.ix = {s: i for i, s in enumerate(self.p) if i > 2}
        self.m = max(map(len, self.ix)); self.cache = {}
    def enc(self, s):
        s = " " + s; o = []; i = 0
        while i < len(s):
            for n in range(self.m, 0, -1):
                t = self.ix.get(s[i:i+n]) if i + n <= len(s) else None
                if t is not None: o.append(t); i += n; break
            else: raise ValueError(s)
        return o
    def dec(self, t): return "".join(self.p[i] for i in t if i > 2)
if __name__ == "__main__":
    build(); t = Tok(); print(len(t.p), t.m, sum(len(x) for x in t.p[3:]), t.p[3:])
