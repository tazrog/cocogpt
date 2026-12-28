"""test_coco.py -- run cocogpt.dsk in the CoCo Nano emulator, headless.

The test build (-DTESTING) always takes the likeliest word, and keeps a copy of
its last logits at $2E00. Both must equal train/sim.py's, bit for bit, which
checks every multiply and every cached key and value of the exchange. The rest
run the real disk. Jobs are separate emulators, four at a time.
"""
import concurrent.futures as cf, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "train")); from sim import Sim
EMU = os.environ.get("COCO_EMU", os.path.expanduser("~/coconano/coco2/emu/build/coconano-emu"))
ROMS = os.environ.get("COCO_ROMS", os.path.expanduser("~/CoCo Nano profiles/ROMS"))
BOOT = 1500                                    # fields to boot, load and start

def emu(dsk, script, coco3=False, timeout=280):
    """run a script on a scratch card with dsk in drive 0; returns stdout"""
    with tempfile.TemporaryDirectory(prefix="cocogpt-test-") as d:
        card, cfg = d + "/card", d + "/cfg"
        for x in ("CARTS", "DISKS", "TAPES/BLANK", "PRINTS", "CUSTOM"): os.makedirs(f"{card}/{x}")
        os.makedirs(cfg); shutil.copytree(ROMS, card + "/ROMS"); shutil.copy(dsk, card + "/DISKS/COCOGPT.DSK")
        open(card + "/TAPES/BLANK/BLANK0.CAS", "wb").write(bytes(262144)); open(d + "/s", "w").write("\n".join(script) + "\n")
        r = subprocess.run([EMU, card, "--coco3" if coco3 else "--coco2", "--no-fujinet", "--script", d + "/s"], capture_output=True, text=True,
                           timeout=timeout, env=dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", LD_PRELOAD=ROOT + "/build/novsync.so", XDG_CONFIG_HOME=cfg))
        return r.stdout
MOUNT = ["100 key F2", "110 key Return", "115 key Escape", "120 key Escape", '150 text "RUN\\"COCOGPT\\"\\r"']

MOUNT3 = ["100 key F12", "105 key Down", "110 key Down", "115 key Return", "125 key Return", "135 key Escape", "140 key Escape"] + MOUNT[4:]
def screens(out): return re.findall(r"(?:^\|.{32}\|\n?){16}", out, re.M)
def words(scr): return " ".join(re.sub(r"[|#]", " ", scr).split())
def build_shim(): subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", ROOT + "/build/novsync.so", HERE + "/novsync.c"], check=True)
def build_test():
    d = ROOT + "/build/test.dsk"; run = lambda *a: subprocess.run(a, check=True, cwd=ROOT, capture_output=True)
    run("lwasm", "--decb", "-DTESTING", "-lbuild/test.lst", "-obuild/TEST3.BIN", "src/cocogpt.asm")
    shutil.copy(ROOT + "/cocogpt.dsk", d); run("decb", "copy", "-r", "-2", "-b", "build/TEST3.BIN", d + ",GPT3.BIN"); return d
def exact(q, coco3=False, fast=False):
    """same words and same final logits as the simulator; also the speed"""
    s = Sim(); tr = []; a = s.ask(q, trace=tr); n = s.pos; f = BOOT; sc = (MOUNT3 if coco3 else MOUNT)[:]
    if fast: sc.append(f"{f} key Home"); f += 30
    sc.append(f'{f} text "{q}\\r"'); f += 6 * len(q) + 3
    end = f + n * (50 if fast else 95) + 100
    sc += [f"{t} dump 0619 1" for t in range(f, end, 10)] + [f"{end} screen", f"{end+1} dump 2E00 200", f"{end+2} quit"]
    out = emu(ROOT + "/build/test.dsk", sc, coco3); scr = screens(out)
    if not scr: return False, f"{q}: no screen\n{out[-500:]}"
    dump = lambda a: b"".join(bytes.fromhex(l[5:]) for l in out.splitlines() if l.startswith(a + ":"))
    pos, lg = dump("0619"), dump("2e00")
    got = [int.from_bytes(lg[i:i+2], "big", signed=True) for i in range(0, 512, 2)]
    same = got == list(tr[-1]); said = words(scr[-1]).split("> " + q)[-1].strip().rstrip("> ").strip()
    ch = [i for i in range(1, len(pos)) if pos[i] != pos[i-1] and pos[i]]
    rate = (ch[-1] - ch[0]) * 10 / 59.94 / max(1, len(ch) - 1) if len(ch) > 1 else 0
    ok = (same or coco3) and said.replace(" ", "") == a.replace(" ", "")
    return ok, f"{'coco3 ' if coco3 else ''}{'2x ' if fast else ''}{q} -> {said} [{'same words' if coco3 else f'''logits {'exact' if same else 'DIFFER'}, {rate:.2f} s/piece'''}]" + ("" if ok else f"\n   expected {a}")
def refresh(keys):
    """at double speed, no row of a real CoCo 2's RAM is left too long (test/refresh.c)"""
    r = subprocess.run([ROOT + "/build/refresh", ROOT + "/build/GPT3.BIN", ROOT + "/build/weights.bin", keys], capture_output=True, text=True, timeout=60)
    l = r.stdout.splitlines(); cut = "!" not in keys or "STORY" in r.stdout and "THEY" not in r.stdout and r.stdout.count("|>") == 3
    return r.returncode == 0 and len(l) > 2 and cut, f"RAM refresh, {keys}: " + " | ".join(l[-2:] if r.returncode == 0 and cut else l)
def long(qs):
    """many questions in a row, in the quick harness: the screen scrolls, and every answer is still exact"""
    s = Sim(); want = []
    for q in qs: tr = []; want.append((s.ask(q, trace=tr), tr[-1]))
    r = subprocess.run([ROOT + "/build/refresh", ROOT + "/build/TEST3.BIN", ROOT + "/build/weights.bin", "*" + "/".join(qs) + "/"], capture_output=True, text=True,
                       timeout=100, env=dict(os.environ, DUMP="2E00,200")).stdout
    ans = re.split(r"^@", r, flags=re.M)[1:]; bad = [] if len(ans) == len(qs) else [f"{len(ans)} answers"]
    for q, (w, lg), a in zip(qs, want, ans):
        head, scr = a.split("\n", 1); h = bytes.fromhex(head.split()[1])
        if [int.from_bytes(h[i:i+2], "big", signed=True) for i in range(0, 512, 2)] != list(lg) or re.sub(r"\s", "", w)[-50:] not in re.sub(r"[\s|]", "", scr): bad.append(q + " -> " + w)
    return not bad, f"{len(qs)} questions in a row, from {qs[0]}" + "".join("\n   wrong: " + b for b in bad)
def keys():
    """BREAK stops an answer and the next question works; the screen scrolls; BREAK at the prompt gives BASIC"""
    b = BOOT; out = emu(ROOT + "/cocogpt.dsk", MOUNT + [f"{b} key Home", f'{b+30} text "TELL ME A STORY\\r"', f"{b+900} keydown Escape", f"{b+960} keyup Escape",
        f"{b+1200} screen", f'{b+1210} text "HELLO\\r"', f"{b+2000} screen"] + [f'{b+2010+i*20} text "\\r"' for i in range(16)] +
        [f"{b+2500} screen", f"{b+2510} key Escape", f"{b+3000} screen", f"{b+3001} quit"])
    s = [words(x) for x in screens(out)]
    ok = len(s) == 4 and s[0].rstrip().endswith(">") and "THE END" not in s[0] and len(s[1]) > len(s[0]) + 10 and s[2].startswith("COCOGPT") \
        and "HELLO" not in s[2].split("64K")[1] and "EXTENDED" in s[3] and "OK" in s[3]
    return ok, "BREAK, scrolling, back to BASIC" + ("" if ok else "\n" + "\n".join(s))
if __name__ == "__main__":
    build_shim(); build_test()
    jobs = [(exact, q) for q in ("TELL ME A STORY ABOUT A DRAGON", "WHAT IS 7+8", "MY NAME IS ROGER", "TELL ME A JOKE", "WHAT CAN YOU DO", "XYZZY 99 QQ", "HOW MANY COLORS DOES THE COCO HAVE", "WHAT IS PMODE")]
    subprocess.run([HERE + "/build_refresh.sh"], check=True)
    jobs = [(refresh, k) for k in ("*TELL ME A STORY ABOUT A DRAGON/WHAT IS 7+8/", "*WHAT CAN YOU DO/WHAT IS PMODE/CAN YOU PLEASE TELL ME ANOTHER LITTLE STORY ABOUT A WIZARD/",
                                   "*TELL ME A STORY~!HELLO/", "*TELL ME A STORY~*   *HELLO/")] + jobs
    import corpus; every = [q for l in (corpus.QA, corpus.COCO) for qs, _ in l for q in qs[:2]] + ["TELL ME A STORY ABOUT A " + a for a in corpus.ANIMALS]
    jobs += [(long, every[i::6]) for i in range(6)]
    jobs += [(exact, "WHO ARE YOU", False, True), (exact, "TELL ME A STORY", True), (exact, "HELLO", True, True), (keys,)]
    if len(sys.argv) > 1: jobs = eval(f"jobs[{sys.argv[1]}]")      # test_coco.py :4 -- only the first four
    bad = 0
    with cf.ThreadPoolExecutor(4) as ex:
        for f in cf.as_completed([ex.submit(*j) for j in jobs]):
            ok, m = f.result(); bad += not ok; print("ok  " if ok else "FAIL", m, flush=True)
    sys.exit(bad > 0)
