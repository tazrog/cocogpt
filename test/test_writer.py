"""test_writer.py [ROMDIR] -- cocogptb.dsk, in test/coco.c's CoCo 2 with the real ROMs, on copies.

Asks for every kind of program, saves each on a second disk, and compares the file with what
writer/programs.py makes of the same plan; then real BASIC loads every one and runs some. Then the
word scores against train/sim.py, bit for bit, the RAM refresh, and all that can go wrong with a disk."""
import concurrent.futures as cf, os, re, shutil, subprocess, sys, tempfile
TEST = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(TEST); sys.path.insert(0, ROOT + "/writer")
from learn import *
ROMS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("COCO_ROMS", os.path.expanduser("~/CoCo Nano profiles/ROMS")) + "/COCO2"
B = ROOT + "/build"; DSK = ROOT + "/cocogptb.dsk"; WORDS_IN = 'HI, "COCO" FANS!'
def emu(lines): return subprocess.run([B + "/coco", ROMS], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=110).stdout
def sh(*a): return subprocess.run(a, check=True, capture_output=True, text=True).stdout
def flat(s): return " ".join(re.sub(r"\|\n\|", "", s).replace("|", " ").replace("#", " ").split())
def tight(s): return re.sub(r"[\s|#]", "", s)
START = ["run 3", 'type RUN"COCOGPTB"\\r', "wait 60 GARBLES", "answer 5"]
def quoted(t): return t.replace("\\", "")
def asks(i):
    """a request for kind i, with all the numbers it takes; and what its plan must come to"""
    k = KINDS[i]; qs = [q for q in k.things + k.acts if "{w}" not in q]; q = max(qs, key=lambda q: (q.count("{"), -len(q)))
    for j, a in enumerate(k.args): q = q.replace("{%d}" % (j + 1), "BLUE" if a.color else str([12, 35, 3][j]))
    return q
def plan_vals(k, q, plan):
    ns = [int(re.sub(r"\D", "", m) or 0) if m.strip().isdigit() else WORDS[m.strip()] for m in re.findall(r" (?:\d+|(?:%s)(?= |$))" % "|".join(WORDS), " " + q)]; v = []
    for a, p in zip(k.args, re.findall("#[^#]+", plan)[1:]):
        x = a.default
        if p in ("#1", "#2", "#3") and not a.color and int(p[1]) <= len(ns): x = ns[int(p[1]) - 1]
        if p[1] == "=" and a.color and int(p[2:]) >= a.lo: x = int(p[2:])
        v.append(x)
    return v
def kinds(g, t):
    from sim import Sim
    s = Sim(BRAIN); s.t = T2(); d = f"{t}/k{g[0]}.dsk"; o = d + ".out"; sh("decb", "dskini", d); bad = []; want = {}
    sc = [f"mount 0 {DSK}", f"mount 1 {d}"] + START
    for i in g:
        k = KINDS[i]; q = asks(i); pl = s.ask(q)
        if not pl.startswith("#K" + k.name + "#" * bool(k.args)): bad.append(f"{q} -> {pl}"); continue
        want[k.name] = render(k, plan_vals(k, q, pl), [WORDS_IN])
        sc += [f"type {q}\\r"]
        if k.texts: sc += [f"wait 60 {k.texts[0]}", "run .3", f"type {WORDS_IN}\\r"]
        n = pages(want[k.name]); sc += ["wait 60 KEY: MORE", "run .2", "screen", "type  ", "run .5"] * (n - 1)
        sc += [f"wait 60 (ENTER: {k.name},", "run .2", "screen", "type \\r", "wait 5 DRIVE 0-3?", "run .2", "type 1", f"wait 30 RUN\"{k.name}:1\"", "answer 5"]
    out = emu(sc + [f"keep 1 {o}", "type \\b", "wait 9 DISK EXTENDED", "run 1"] + [x for n in want for x in (f'type NEW:LOAD"{n}:1"\\r', "run 1", "type PRINT FRE(0)\\r", "run .5", "screen")])
    if "TIMEOUT" in out: return [out[-1200:]], str(g)
    for n, w in want.items():
        f = f"{t}/{n}.txt"; sh("decb", "copy", "-a", f"{o},{n}.BAS", f); got = open(f, newline="").read().replace("\r", "\n")
        if got.rstrip("\n") != w.rstrip("\n"): bad.append(f"{n}: the file differs\n{got}\n--\n{w}")
    if len(re.findall(r"BAS\s+0\s+A\s+1", sh("decb", "dir", o))) != len(want): bad.append(sh("decb", "dir", o))
    seen = tight(out)
    for n, w in want.items():
        if tight(w)[:40] not in seen: bad.append(n + ": listing not shown")
    if re.search(r"\?[A-Z/0-9]{2} ERROR", flat(out)): bad.append("BASIC does not load one: " + flat(out)[-600:])
    return bad, "saved and loaded: " + " ".join(want)
def pages(s):
    n, r = 1, 0
    for l in s.rstrip("\n").split("\n"):
        k = max(1, (len(l) + 31) // 32)
        if r + k > 14: n += 1; r = 0
        r += k
    return n + (r > 12)
def exact(t, qs, fast):
    from sim import Sim
    s = Sim(BRAIN); s.t = T2(); d = t + "/exact.dsk"; bad = []; sc = [f"mount 0 {d}"] + START + (["type \\c"] if fast else []); want = []
    for q in qs:
        tr = []; pl = s.ask(q, trace=tr); k = next((k for k in KINDS if re.match(f"#K{k.name}(#|$)", pl)), None); n = 1 + len(k.args) if k else 1
        want.append(tr[n - 1]); sc += [f"type {q}\\r", f"wait 90 (ENTER: {k.name}," if k else "answer 90", "run .4", "dump E600 200"] + (["type \\b", "answer 5"] if k else [])
        assert not k or (pages(render(k)) == 1 and not k.texts), (q, pl)
    out = emu(sc + ["refresh"]); D = re.findall(r"^e600:(\w+)", out, re.M)
    if len(D) != len(qs): return [out[-900:]], "exact"
    for q, w, h in zip(qs, want, D):
        h = bytes.fromhex(h); g = [int.from_bytes(h[k:k+2], "big", signed=True) for k in range(0, 512, 2)]
        if g != list(w): bad.append(q + ": word scores differ")
    r = [float(x) for x in re.search(r"refresh (\S+) (\S+)", out).groups()]
    if r[0] > 2 or r[1] > 4: bad.append(f"refresh {r}")
    return bad, f"{len(qs)} plans exact to the bit, refresh {r[0]} ms of 2, {r[1]} of 4"
def steps(name, sc, must, never=(), check=None):
    out = emu(sc); f = flat(out); bad = [m for m in must if tight(m) not in tight(out)] + ["NOT " + m for m in never if tight(m) in tight(out)]
    if "TIMEOUT" in out: bad.append("timeout")
    if check: bad += check()
    return [f"{bad}\n{out[-1300:]}"] if bad else [], name
SAVE = lambda n, dr="1", k="COIN": [f"wait 60 (ENTER: {k},", "run .4", f"type {n}\\r", "wait 5 DRIVE 0-3?", "run .2", f"type {dr}"]
COIN = ["type FLIP A COIN 25 TIMES\\r"]
def problems(t, ex):
    def new(n): d = f"{t}/{n}.dsk"; sh("decb", "dskini", d); return d
    j = []; go = lambda *a, **k: j.append(ex.submit(steps, *a, **k)); m = [f"mount 0 {DSK}"]
    def same(a, b): return lambda: [] if open(a, "rb").read() == open(b, "rb").read() else ["the disk was changed"]
    d = new("taken"); open(t + "/x", "w").write("10 REM MINE\n"); sh("decb", "copy", "-0", "-a", "-t", t + "/x", d + ",COIN.BAS")
    go("a name that is taken: nothing is overwritten, another name works", m + [f"mount 1 {d}"] + START + COIN + SAVE("") + ["wait 20 THAT NAME IS TAKEN", "screen", f"keep 1 {d}.a"] + SAVE("MY COIN/BAS") + ['wait 20 RUN"MYCOIN:1"', "screen", f"keep 1 {d}.b"], ["THAT NAME IS TAKEN"],
       check=lambda: same(d, d + ".a")() + [] * len(sh("decb", "copy", "-b", d + ",COIN.BAS", t + "/y1") + sh("decb", "copy", "-b", d + ".b,COIN.BAS", t + "/y2")) + ([] if open(t + "/y1", "rb").read() == open(t + "/y2", "rb").read() else ["the old file is gone"]))
    f = new("full"); open(t + "/big", "wb").write(bytes(2304 * 68)); sh("decb", "copy", "-2", "-b", t + "/big", f + ",BIG.BIN")
    go("a full disk", m + [f"mount 1 {f}"] + START + COIN + SAVE("A") + ["wait 20 THAT DISK IS FULL", "screen", f"keep 1 {f}.a"], ["THAT DISK IS FULL"], check=lambda: same(f, f + ".a")())
    e = new("dir"); b = bytearray(open(e, "rb").read()); o = (17 * 18 + 2) * 256
    for i in range(72): b[o + 32 * i:o + 32 * i + 16] = b"F%07dBAS" % i + b"\0\xff\x00\0\0"
    open(e, "wb").write(b); go("a full directory", m + [f"mount 1 {e}"] + START + COIN + SAVE("A") + ["wait 20 THAT DISK IS FULL", f"keep 1 {e}.a"], [], check=lambda: same(e, e + ".a")())
    p = new("prot"); go("a write protected disk, then no disk in drive 2, then BREAK", m + [f"mount 1 {p}", "protect 1"] + START + COIN + SAVE("A") + ["wait 30 WRITE PROTECTED", "screen", f"keep 1 {p}.a"] + SAVE("A", "2") + ["wait 60 DISK ERROR", "screen", "run .3", "type \\b", "answer 5", "screen"], [], check=lambda: same(p, p + ".a")())
    z = t + "/zero.dsk"; open(z, "wb").write(bytes([0x55]) * 161280); go("a disk that is not Disk BASIC's", m + [f"mount 1 {z}"] + START + COIN + SAVE("A") + ["wait 30 NOT A DISK BASIC DISK", f"keep 1 {z}.a"], [], check=lambda: same(z, z + ".a")())
    w = t + "/own.dsk"; shutil.copy(DSK, w)
    def own():
        a, c = open(w, "rb").read(), open(w + ".a", "rb").read(); ch = {i // 256 for i in range(len(a)) if a[i] != c[i]}
        return ([] if len(ch) <= 4 else [f"sectors changed: {sorted(ch)}"]) + [x for x in ("WRITER.BIN", "BRAIN.GPT", "PROGRAMS.DAT") if (sh("decb", "copy", "-b", f"{w},{x}", t + "/u"), sh("decb", "copy", "-b", f"{w}.a,{x}", t + "/v")) and open(t + "/u", "rb").read() != open(t + "/v", "rb").read()]
    go("one drive: save on its own disk, twice, then RUN it", [f"mount 0 {w}"] + START + COIN + SAVE("", "\\r") + ['wait 20 RUN"COIN"', "answer 5", "type ROLL 3 DICE\\r"] + SAVE("DD", "0", "DICE") + ['wait 20 RUN"DD"', "answer 5", f"keep 0 {w}.a", "type \\b", "wait 9 DISK EXTENDED", "run 1", 'type RUN"COIN"\\r', "run 5", "screen", 'type RUN"DD"\\r', "run 4", "screen"], ["HEADS:", "DIE 3 IS"], ["ERROR"], check=own)
    s = new("swap"); go("one drive, another disk: it asks for its own back", m + START + COIN + ["wait 60 SAVE IT AS?", f"mount 0 {s}", "run .2", "type \\r", "wait 5 DRIVE 0-3?", "run .2", "type 0", 'wait 20 RUN"COIN"', "answer 5"] + COIN + ["wait 60 PUT THE COCOGPT BASIC DISK", "run .5", "screen", f"mount 0 {DSK}", "type  ", "wait 60 SAVE IT AS?", "screen"], ["DRIVE 0 AND PRESS A KEY", "SAVE IT AS?"])
    go("replies, HELP, limits, BREAK at every question, no words, odd names", m + [f"mount 1 {new('odd')}"] + START + sum(([f"type {q}\\r", "answer 60", "screen"] for q in ("HELLO", "THANK YOU", "WRITE A CHESS GAME", "WHO ARE YOU")), []) +
       ["type HELP\\r", "wait 60 KEY: MORE", "run .2", "screen", "type  ", "run .5", "wait 5 KEY: MORE", "run .2", "type  ", "run .5", "screen", "answer 5"] + ["type DRAW A CIRCLE WITH A RADIUS OF 70000\\r", "wait 60 PRESS A KEY.", "run .2", "screen", "type  ", "wait 60 (ENTER: CIRCLE,", "screen", "run .2", "type ./:\\r", "run .5", "wait 5 SAVE IT AS?", "run .2", "type AVERYLONGNAME/BAS:2\\r", "wait 5 DRIVE", "run .2", "type 7", "run .5", "type 1", 'wait 20 RUN"AVERYLON:1"', "answer 5", "screen",
       "type PRINT HELLO WORLD\\r", "wait 60 WHAT SHOULD IT SAY?", "run .2", "type \\r", "run .5", "screen", "type \\b", "answer 5", "type PLAY TIC TAC TOE\\r", "wait 60 KEY: MORE", "run .2", "type \\b", "answer 5", "type FLIP A COIN\\r", "wait 60 (ENTER: COIN,", "run .2", "type X\\r", "wait 5 DRIVE", "run .2", "type \\b", "answer 5", "screen", "type FLIP A COIN\\r", "run 3", "type \\b", "answer 9"],
       ["WHAT PROGRAM SHALL I WRITE", "YOU ARE WELCOME", "I CAN NOT WRITE THAT ONE", "TINY AI", "GAMES: GUESS", "DRAW A BLUE BOX", "THAT NUMBER WILL NOT DO. I USED 95", "(128,96),95,C"])
    return j
if __name__ == "__main__":
    sh("gcc", "-O2", "-w", "-o", B + "/coco", TEST + "/coco.c"); n = 0
    # the last word scores, put in RAM that nothing else uses
    src = open(ROOT + "/src/cocogpt.asm").read().replace("ldu  #$2E00", "ldu  #$E600"); open(ROOT + "/src/.t.asm", "w").write(src)
    try: sh("lwasm", "--decb", "-DWRITER", "-DTESTING", "-o" + B + "/TESTW.BIN", ROOT + "/src/.t.asm")
    finally: os.remove(ROOT + "/src/.t.asm")
    with tempfile.TemporaryDirectory() as t, cf.ThreadPoolExecutor(6) as ex:
        shutil.copy(DSK, t + "/exact.dsk"); sh("decb", "copy", "-r", "-2", "-b", B + "/TESTW.BIN", t + "/exact.dsk,WRITER.BIN")
        ix = list(range(len(KINDS))); j = [ex.submit(exact, t, ["FLIP A COIN 40 TIMES", "MAKE THE SCREEN PURPLE", "HELLO", "COUNT FROM TWENTY TO 90 BY 7", "PRINT 5 RANDOM NUMBERS FROM 1 TO 9 OR 10 OR 11", "WRITE A 3D CHESS GAME X5 FOR 2"], True)]
        j += [ex.submit(kinds, ix[a::11], t) for a in range(11)] + problems(t, ex)
        for f in cf.as_completed(j): bad, m = f.result(); n += bool(bad); print("FAIL" if bad else "ok  ", m, *("\n     " + b for b in bad), flush=True)
    sys.exit(n > 0)
