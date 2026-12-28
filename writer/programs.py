"""programs.py -- reads programs.txt. `python programs.py` checks it and prints a summary."""
import collections, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
Arg = collections.namedtuple("Arg", "color default lo hi")
Kind = collections.namedtuple("Kind", "name title args texts things acts body")
COLORS = ["BLACK", "GREEN", "YELLOW", "BLUE", "RED", "WHITE", "CYAN", "MAGENTA", "ORANGE"]

def read():
    out = []
    for l in open(os.path.join(HERE, "programs.txt")):
        l = l.rstrip("\n")
        if not l or l[0] == "#": continue
        if l[0] == "=": n, t = l[2:].split(" ", 1); out.append(Kind(n, t, [], [], [], [], [])); continue
        k = out[-1]
        if l[0] == ":": c = l[1] == "c"; k.args.append(Arg(c, *map(int, l[1 + c:].split())))
        elif l[0] == "?": k.texts.append(l[2:])
        elif l[:2] == "n ": k.things.extend(l[2:].split("/"))
        elif l[:2] == "v ": k.acts.extend(l[2:].split("/"))
        elif l[0].isdigit(): k.body.append(l)
        else: raise SystemExit("what is " + l)
    return out
KINDS = read()

def render(k, vals=None, texts=()):
    """the listing, as the CoCo makes it"""
    vals = list(vals or []) + [a.default for a in k.args][len(vals or []):]
    s = "\n".join(k.body)
    for i, (a, v) in enumerate(zip(k.args, vals)): s = s.replace("{%d}" % (i + 1), str(min(max(v, a.lo), a.hi)))
    for c, t in zip("AB", texts): s = s.replace("{%s}" % c, t.replace('"', ""))
    return s + "\n"

if __name__ == "__main__":
    seen = {}
    for k in KINDS:
        assert re.fullmatch("[A-Z][A-Z0-9]{0,7}", k.name) and len(k.title) <= 31 and len(k.args) <= 3 and len(k.texts) <= 1, k.name
        assert all(len(l) < 200 for l in k.body) and len(render(k, [99999] * 3, ["X" * 60])) < 2300, k.name
        assert [int(l.split()[0]) for l in k.body] == [10 * (i + 1) for i in range(len(k.body))], k.name + ": line numbers"
        for q in k.things + k.acts:
            assert q not in seen, (q, seen.get(q), k.name); seen[q] = k.name
            assert all(int(d) <= len(k.args) for d in re.findall(r"\{(\d)\}", q)), q
        bad = set(re.sub(r"\{[1-3AB]\}", "", "".join(k.body))) - set(map(chr, range(32, 95))); assert not bad, (k.name, bad)
    print(len(KINDS), "kinds of program,", len(seen), "ways to ask,", sum(len(k.body) for k in KINDS), "lines of BASIC")
