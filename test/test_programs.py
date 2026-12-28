"""test_programs.py [NAME...] -- every program of writer/programs.txt, run by the real BASIC in test/coco.c.

Each is run with its usual numbers and with its smallest and largest ones; it must never give an ?ERROR,
and must show what is expected here."""
import concurrent.futures as cf, os, re, subprocess, sys, tempfile
TEST = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(TEST); sys.path.insert(0, ROOT + "/writer")
from programs import *
ROMS = os.environ.get("COCO_ROMS", os.path.expanduser("~/CoCo Nano profiles/ROMS")) + "/COCO2"
# what to type (each after a second; a number waits that long) and what must then be on the screen
E = "\\r"
RUN = {
 "GUESS": (["0" + E, "101" + E], "TOO HIGH"), "MINDREAD": (["L" + E, "H" + E, "Y" + E], "I GOT IT IN 3"), "DICE": (["Y" + E, "N" + E], "TOTAL IS"),
 "COIN": ([], "HEADS:"), "ADDQUIZ": (["-1" + E] * 10, "YOU GOT 0 OF 10"), "SUBQUIZ": (["-1" + E] * 10, "YOU GOT 0 OF 10"), "MULQUIZ": (["-1" + E] * 10, "YOU GOT 0 OF 10"),
 "TIMESTAB": ([], "12 X 7 = 84"), "COUNT": ([], "10 DONE!"), "COUNTDWN": ([18], "BLAST OFF!"), "SAYIT": ([], "HELLO, COCO"), "FOREVER": ([3], "HELLO, COCO HELLO"),
 "GREET": (["ANN" + E, "40" + E], "WILL BE 50 YOUR NAME HAS 3"), "TIMER": ([64], "TIME IS UP!"), "STOPWTCH": (["X", 3, "X"], "SECONDS"), "CLOCK": (["12" + E, "59" + E, 58], "1: 0: "),
 "FTOC": (["212" + E, "N" + E], "212 F IS 100 C"), "CTOF": (["100" + E, "N" + E], "100 C IS 212 F"), "METRIC": (["2" + E, "10" + E, "N" + E], "25.4 CENTIMETERS"),
 "AVERAGE": ([f"{i}" + E for i in (1, 2, 3, 4, 10)], "AVERAGE: 4 HIGHEST: 10 LOWEST: 1"), "SUMTO": ([], "ADDS UP TO 5050"), "PRIMES": ([14], "89 97 DONE!"),
 "FIBONAC": ([], "4181 6765"), "FACTORL": ([], "10 ! = 3628800"), "SQUARES": ([E, 1], "10 100 ROOT: 3.16"), "CALC": (["6" + E, "*" + E, "7" + E, "Y" + E, "1" + E, "/" + E, "0" + E, "N" + E], "= 42"),
 "TIP": (["50" + E, "2" + E], "$7.50"), "LOAN": (["1000" + E, "12" + E, "12" + E], "$88.85"), "SAVINGS": (["100" + E, "10" + E], "$259.37"),
 "SORTNUM": ([f"{i}" + E for i in (5, 3, 9, 1, 7)], "1 3 5 7 9"), "SORTNAME": ([f"{i}" + E for i in ("SUE", "BOB", "ANN", "TOM", "JIM")], "ANN BOB JIM SUE TOM"),
 "RANDOM": ([], None), "LOTTO": ([], "LUCKY"), "PASSWORD": ([], None), "SETCOLOR": ([1, "X"], None), "COLORS": ([70, "X"], None), "BLOCKS": ([40, "X"], None), "BOUNCE": ([10, "X"], None),
 "SKETCH": (["\\u\\u\\R\\R\\R\\d\\l", "Q"], None), "JOYDRAW": ([2, "X"], None), "BEEP": ([4], None), "SCALE": ([14], None), "SIREN": ([20], None), "TWINKLE": ([40], None), "BIRTHDAY": ([26, "X"], None),
 "PIANO": (["CDE", "3", "G", "Q"], None), "RANDMUS": ([20], None), "RPS": (["1" + E, "2" + E, "3" + E, "0" + E], "YOU"), "HANGMAN": (["Z" + E, "H" + E], "H"),
 "TICTAC": ([f"{i}" + E for i in (1, 4, 2, 5, 3)], "X WINS!"), "REACT": ([14, "X", 1, "N" + E], "YOU TOOK"), "SLOTS": (["5" + E, "500" + E, "0" + E], "TOO MUCH!"),
 "DODGE": (["X", 60], "CRASH! YOU LASTED"), "MEMORY": ([4, "0" + E], "YOU REMEMBERED 0"), "CAVE": (["E" + E, "N" + E, "W" + E, "E" + E], "YOU FIND GOLD!"), "FORTUNE": (["WILL IT WORK?" + E, "AM I, OR NOT?" + E, E], "ASK A YES"),
 "REVERSE": (["NOON" + E], "A PALINDROME!"), "COUNTLET": (["HELLO THERE, COCO" + E], "LETTERS: 14 VOWELS: 6 WORDS: 3"), "SECRET": (["1" + E, "XYZ HELLO" + E], "ABC KHOOR"),
 "MORSE": (["SOS A" + E, 12], "S ... O --- S ... A .-"), "BANNER": ([5, "X"], None), "HEXCONV": (["1000" + E, "N" + E], "HEX: 3E8 BINARY: 1111101000"), "CHARSET": ([], "65 A"),
 "CHECKBK": (["100" + E, "-30.5" + E, "0" + E], "FINAL BALANCE $69.50"), "NOTES": (["1" + E, "BUY MILK, EGGS" + E, E, 2, "2" + E, 2, "3" + E], "BUY MILK, EGGS 1=WRITE"),
 "GRAPH": ([f"{i}" + E for i in (5, 3, 9, 1, 7)], "9"), "VOLUME": (["3" + E, "2,3,4" + E, "N" + E], "VOLUME: 24")}
GFX = "CIRCLE BOX TRIANGLE STAR LINES RINGS SINE SPIRAL HOUSE FACE".split()

def disk(files, d):
    subprocess.run(["decb", "dskini", d], check=True)
    for n, s in files.items():
        p = f"{d}.{n}"; open(p, "w").write(s); subprocess.run(["decb", "copy", "-0", "-a", "-t", p, f"{d},{n}.BAS"], check=True); os.remove(p)
def emu(lines): return subprocess.run([ROOT + "/build/coco", ROMS], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=110).stdout
def flat(s): return " ".join(re.sub(r"[|#]", " ", s).split())
def one(k, d, how):
    n = k.name; what = f"{n} {how}"
    sc = [f"mount 0 {d}", "run 3", f'type CLS:RUN"{n if how == "usual" else n[:7] + ("L" if how == "low" else "H")}"\\r', "run 2.5"]; keys, want = RUN.get(n, ([], None))
    if how == "usual":
        if n in GFX: sc += ["run 25", "dump 00B7 6", "dump 0E00 1800", "type X", "run 1"]
        for x in keys: sc += [f"run {x}"] if isinstance(x, (int, float)) else [f"type {x}", "run 1.2", "screen"]
        sc += ["run 1.5", "screen"]
    else:                                           # only: does it start and go on without an error?
        for _ in range(4): sc += ["run 3", "screen", "type 1\\r"]
        sc += ["run 1", "screen"]
    out = emu(sc); f = flat(out); bad = []
    m = re.search(r"\?(\S\S) ERROR( IN \d+)?", f)
    if m and not (how != "usual" and m[1] == "SN" and not m[2]) : bad.append(m[0] + ": " + f[-300:])
    if how == "usual" and want and want not in f: bad.append(f"no {want!r}: {f[-300:]}")
    if how == "usual" and n in GFX:
        px = re.search(r"^0e00:(\w+)", out, re.M)[1]; open(f"{ROOT}/build/shot-{n}.hex", "w").write(px)
        if len(set(bytes.fromhex(px))) < 3: bad.append("nothing drawn")
    if how == "usual" and n != "FOREVER" and n not in ("CLOCK", "GUESS", "GRAPH") and not re.search(r"\|OK *\|", out[-1200:]) and n not in ("HANGMAN",): bad.append("did not end: " + flat(out[-560:]))
    return what, bad
if __name__ == "__main__":
    names = sys.argv[1:]; ks = [k for k in KINDS if not names or k.name in names]; n = 0
    subprocess.run(["gcc", "-O2", "-w", "-o", ROOT + "/build/coco", TEST + "/coco.c"], check=True)
    with tempfile.TemporaryDirectory() as t, cf.ThreadPoolExecutor(6) as ex:
        jobs = []
        for i, k in enumerate(ks):
            tx = ["HELLO, COCO"] if k.name != "HANGMAN" else ["HAH"]; d = f"{t}/{i}.dsk"; fs = {k.name: render(k, None, tx)}
            if k.args: fs[k.name[:7] + "L"] = render(k, [0] * 3, [""]); fs[k.name[:7] + "H"] = render(k, [65535] * 3, ["W" * 60])
            disk(fs, d); jobs += [ex.submit(one, k, d, h) for h in ["usual"] + (["low", "high"] if k.args else [])]
        for j in cf.as_completed(jobs):
            w, bad = j.result(); n += bool(bad)
            if bad: print("FAIL", w, *("\n     " + b for b in bad), flush=True)
        print(f"{len(jobs) - n} of {len(jobs)} runs of {len(ks)} programs went well")
    sys.exit(n > 0)
