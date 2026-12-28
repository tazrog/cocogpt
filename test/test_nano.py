"""test_nano.py [MODEL.pt] -- the CoCo Nano version. Whole chats in the quick 6809 harness (test/refresh.c),
greedy, must match nano/sim.py word for word and, after every answer, all 512 logits
bit for bit; then the real disk is loaded and used in the CoCo Nano emulator."""
import concurrent.futures as cf, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT + "/nano", HERE]
from sim import Sim, CHATS
LONG = ["TELL ME A STORY", "MY NAME IS ZED", "TELL ME A STORY ABOUT A DRAGON", "WHAT IS MY NAME", "TELL ME A STORY", "TELL ME A STORY ABOUT A FROG", "WHAT IS MY NAME", "HELLO"]
def chat(c):
    s = Sim(); want = [(s.ask(q), s.lg.copy(), s.forgot) for q in c]; k = "/".join(c) + "/"
    r = subprocess.run([ROOT + "/build/refresh", ROOT + "/build/COCOGPTT.BIN", "-", k], capture_output=True, text=True, timeout=100,
                       env=dict(os.environ, XMEM=ROOT + "/build/nano.bin", DUMP="2800,400")).stdout
    ans = re.split(r"^@", r, flags=re.M)[1:]; bad = [] if len(ans) == len(c) else [f"{len(ans)} answers of {len(c)}: {r[-600:]}"]
    t0 = 0; n = 0
    for q, (w, lg, f), a in zip(c, want, ans):
        head, scr = a.split("\n", 1); h = bytes.fromhex(head.split()[1]); got = [int.from_bytes(h[i:i+2], "big", signed=True) for i in range(0, 1024, 2)]
        said = re.sub(r"\s", "", "".join(l[1:] for l in scr.splitlines() if l.startswith("|")))
        if got != list(lg): bad.append(f"{q}: logits differ")
        if re.sub(r"\s", "", w)[-60:] not in said: bad.append(f"{q}: expected {w}\n{scr}")
    t = float(ans[-1].split()[0]) if ans else 0
    return not bad, f"chat of {len(c)}{' (overflowing: forgot ' + str(sum(x[2] for x in want)) + 'x)' if any(x[2] for x in want) else ''}: {c[0]} ... {want[-1][0]} [{t:.0f} s]" + "".join("\n     " + b for b in bad)
def disk(coco3):
    from test_coco import emu, MOUNT, MOUNT3, screens, words
    m = [l.replace("COCOGPT", "COCOGPTN") for l in (MOUNT3 if coco3 else MOUNT)]; b = 4200
    out = emu(ROOT + "/cocogptn.dsk", m + [f"{b} screen", f'{b} text "MY NAME IS ROGER\\r"', f'{b+1500} text "WHAT IS MY NAME\\r"', f"{b+3000} screen", f"{b+3001} quit"], coco3)
    s = [words(x) for x in screens(out)]
    if coco3: return "NEEDS A COCO NANO" in s[0], "the emulator's CoCo 3 has no extended memory: the loader says so and stops"
    ok = len(s) == 2 and "COCOGPT NANO" in s[0] and s[1].count("ROGER") >= 2
    return ok, f"disk in the emulator, {'CoCo 3' if coco3 else 'CoCo 2'}: " + (s[-1].split("BREAK: STOP")[-1] if s else out[-300:])
if __name__ == "__main__":
    from test_coco import build_shim; build_shim(); subprocess.run([HERE + "/build_refresh.sh"], check=True)
    jobs = [(chat, c) for c in CHATS + [LONG]] + [(disk, False), (disk, True)]
    if len(sys.argv) > 1: jobs = eval(f"jobs[{sys.argv[1]}]")
    bad = 0
    with cf.ThreadPoolExecutor(3) as ex:
        for f in cf.as_completed([ex.submit(*j) for j in jobs]): ok, m = f.result(); bad += not ok; print("ok  " if ok else "FAIL", m, flush=True)
    sys.exit(bad > 0)
