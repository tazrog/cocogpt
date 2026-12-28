"""test_topics.py [ROMDIR] -- the four topic disks, in test/coco.c's CoCo 2 with the real ROMs.

For every topic: RUN, choose it, ask its questions; the answers and the last word scores must be
train/sim.py's, bit for bit (a build with -DTESTING, on copies of the disks). Then the disks
as they are: menus, wrong and missing disks, one drive only, BREAK, and the RAM refresh."""
import concurrent.futures as cf, os, re, shutil, subprocess, sys
TEST = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(TEST) + "/topics")
from topics import *
ROMS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("COCO_ROMS", os.path.expanduser("~/CoCo Nano profiles/ROMS")) + "/COCO2"
B = ROOT + "/build"; TD = B + "/testdisks"
def emu(lines): return subprocess.run([B + "/coco", ROMS], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=110).stdout
def disks(d, ns=(0, 1, 2, 3)): return [f"mount {n} {d}/cocogpt{n}.dsk" for n in ns]
START = ["run 3", 'type RUN"COCOGPT"\\r', "wait 40 PRESS A-O", "run .5"]
def key(t): return "ABCDEFGHIJKLMNO"[[x.name for x in TOPICS].index(t.name)]
def flat(s): return re.sub(r"[\s|#]", "", s)
def topic(name, fast):
    t = BY[name]; path = use(name); from sim import Sim; import tok
    s = Sim(path); qs = t.ask + ["WHAT IS A ZORBLAT"]
    sc = disks(TD) + START + ["type " + key(t), "wait 60 CLEAR:", "run .5"] + (["type \\c"] if fast else []); want = []
    for q in qs:
        tr = []; want.append((s.ask(q, trace=tr), tr[-1])); sc += [f"type {q}\\r", "answer 140", "dump 2E00 200", "screen"]
    out = emu(sc + ["refresh"]); dumps = re.findall(r"^2e00:(\w+)", out, re.M); scr = re.findall(r"(?:^\|.{32}\|\n){16}", out, re.M); bad = []
    for i, q in enumerate(qs):
        if i >= len(dumps): bad.append(f"no answer to {q}: {out[-700:]}"); break
        h = bytes.fromhex(dumps[i]); g = [int.from_bytes(h[k:k+2], "big", signed=True) for k in range(0, 512, 2)]
        said = flat(scr[i]).split(flat("> " + q))[-1].rstrip(">")
        if g != list(want[i][1]): bad.append(f"{q}: word scores differ")
        if said != flat(want[i][0]): bad.append(f"{q}: said {said}, not {want[i][0]}")
    r = re.search(r"refresh (\S+) (\S+)", out); gap = [float(x) for x in r.groups()] if r else [9, 9]
    if gap[0] > 2 or gap[1] > 4: bad.append(f"RAM refresh {gap}")
    return bad, f"{name}: {len(qs)} answers exact" + (f", refresh {gap[0]} ms of 2, {gap[1]} of 4" if fast else "")
def steps(name, sc, *must):
    out = emu(sc); f = re.sub(r"[|#]", " ", out); f = " ".join(f.split()); bad = [m for m in must if m not in f]
    if "TIMEOUT" in out: bad.append("timeout")
    return [f"missing {bad}:\n{out[-1300:]}"] if bad else [], name
def jobs():
    j = [(topic, t.name, i % 2 == 1) for i, t in enumerate(TOPICS)]; R = ROOT; up = "wait 60 CLEAR:"
    j.append((steps, "one drive: asks for disks, remembers drive 0", disks(R, [0]) + START + ["type E", "wait 60 PUT DISK COCOGPT1", "run .5", f"mount 0 {R}/cocogpt1.dsk", "type  ", up, "run .5", "screen",
        "type \\b", "wait 5 PRESS A-O", "type G", up, "screen", "type \\b", "wait 5 PRESS A-O", "type A", "wait 60 PUT DISK COCOGPT0", "screen", "run .5", f"mount 0 {R}/cocogpt0.dsk", "type  ", up, "screen"],
        "COCOGPT WORLD HISTORY", "COCOGPT GEOGRAPHY", "PUT DISK COCOGPT0", "COCOGPT GENERAL"))
    j.append((steps, "wrong disk in the drive, then BREAK to the menu", disks(R, [0]) + [f"mount 2 {R}/cocogpt3.dsk"] + START + ["type H", "wait 60 PUT DISK COCOGPT2", "run .5", "type \\b", "wait 5 PRESS A-O", "type C", up, "screen"], "COCOGPT SCIENCE"))
    j.append((steps, "BREAK stops an answer, then menu, then BASIC", disks(R) + START + ["type A", up, "run .5", "type TELL ME A STORY\\r", "run 14", "type \\b", "answer 5", "type HELLO\\r", "answer 60", "screen", "type \\b", "wait 5 PRESS A-O", "run .5", "screen",
        "type \\b", "wait 9 DISK EXTENDED", "run 1", "type DIR\\r", "run 4", "screen"], "> HELLO", "O SPORTS DISK 3", "COCO GPT 2 B 17"))
    j.append((steps, "every topic in one sitting, double speed kept", disks(R) + START + ["type \\c"] + sum(([f"type {key(t)}", up, "run .3", "screen", "type \\b", "wait 5 PRESS A-O"] for t in TOPICS), []), *["COCOGPT " + t.title for t in TOPICS]))
    return j
if __name__ == "__main__":
    run = lambda *a: subprocess.run(a, check=True, cwd=ROOT, capture_output=True)
    os.makedirs(TD, exist_ok=True)
    try:
        run("gcc", "-O2", "-w", "-o", B + "/coco", TEST + "/coco.c"); run("lwasm", "--decb", "-DTOPICS", "-DTESTING", "-obuild/TESTT.BIN", "src/cocogpt.asm")
        for n in range(4): shutil.copy(f"{ROOT}/cocogpt{n}.dsk", TD)
        run("decb", "copy", "-r", "-2", "-b", "build/TESTT.BIN", TD + "/cocogpt0.dsk,GPT.BIN"); n = 0
        with cf.ProcessPoolExecutor(6) as ex:
            for f in cf.as_completed([ex.submit(*j) for j in jobs()]):
                bad, m = f.result(); n += bool(bad); print("FAIL" if bad else "ok  ", m, *("\n     " + b for b in bad), flush=True)
    finally: shutil.rmtree(TD)
    sys.exit(n > 0)
