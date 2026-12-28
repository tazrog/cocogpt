"""learn.py [steps [peak-lr [again]]] -- trains the program writer's brain, writer/brain.pt and vocab.json.
learn.py score -- marks it, also on the unseen requests of held.txt.  learn.py show -- prints some lessons.

It answers a request with a plan, not with words: a piece for the kind of program, then one for each of
its numbers: #n, the n-th number typed; =v, that color; or #D, the usual. It never sees a number itself:
the CoCo puts #1 to #4 in their places (see numbers()), so none is ever misread.
Or one piece for something to say (REPLIES). The network and training are the topics' (topics/fast.c)."""
import collections, os, random, re, subprocess, sys, tempfile
import numpy as np
from programs import *
sys.path.insert(0, os.path.join(ROOT, "train")); sys.path.append(os.path.join(ROOT, "topics"))   # (both have an export.py)
import tok, corpus
from corpus import loosen, noun, norm
BRAIN = os.environ.get("BRAIN", os.path.join(HERE, "brain.pt")); tok.VOCAB = os.path.join(HERE, "vocab.json")
REPLIES = ["HELLO", "HELP", "NO", "THANKS", "BYE", "WHO"]
VALUES = 9
# their names in vocab.json start with "#", which nobody can type to it. The order is the CoCo's (export.py)
SPECIAL = ["#K" + k.name for k in KINDS] + ["#R" + r for r in REPLIES] + ["#1", "#2", "#3", "#4", "#D"] + [f"#={v}" for v in range(VALUES)]
WORDS = {w: i + 2 for i, w in enumerate("TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE".split())}
WORDS.update(FIFTEEN=15, TWENTY=20, THIRTY=30, FIFTY=50, HUNDRED=100)   # (not ONE: "one of those")
HUES = {0: ["BLACK"], 1: ["GREEN"], 2: ["YELLOW"], 3: ["BLUE"], 4: ["RED"], 5: ["WHITE"], 6: ["CYAN", "LIGHT BLUE"], 7: ["MAGENTA", "PURPLE", "PINK"], 8: ["ORANGE"]}
THING = ["", "WRITE", "WRITE ME", "MAKE", "MAKE ME", "CREATE", "I WANT", "I NEED", "GIVE ME", "BUILD", "BUILD ME", "CAN YOU WRITE", "CAN YOU MAKE", "PLEASE WRITE", "CODE", "PROGRAM",
         "I WOULD LIKE", "COULD YOU WRITE ME", "LETS MAKE", "SHOW ME", "GENERATE", "HOW DO I WRITE", "HOW DO I MAKE", "WRITE A PROGRAM FOR", "WRITE CODE FOR", "WRITE THE CODE FOR", "WRITE BASIC FOR"]
ACT = ["", "WRITE A PROGRAM TO", "WRITE A PROGRAM THAT WILL", "WRITE A BASIC PROGRAM TO", "MAKE A PROGRAM TO", "MAKE A PROGRAM THAT CAN", "A PROGRAM TO", "I WANT TO", "I WANT A PROGRAM TO", "PLEASE",
       "CAN YOU", "HOW DO I", "MAKE THE COCO", "MAKE THE COMPUTER", "I NEED A PROGRAM TO", "WRITE CODE TO", "CREATE A PROGRAM TO", "WRITE SOMETHING TO", "GIVE ME A PROGRAM TO", "PROGRAM THE COCO TO",
       "HELP ME", "WRITE A GAME TO", "LET ME", "WRITE A PROGRAM THAT LETS ME", "PROGRAM TO"]
AFTER = ["IN BASIC", "FOR THE COCO", "FOR ME", "PLEASE", "FOR MY KIDS", "FOR SCHOOL", "ON THE SCREEN", "IN COLOR BASIC", "NOW", "PROGRAM", "FOR FUN"]
SAME = [tuple(x.split("=")) for x in """DRAW=MAKE,DRAW=PAINT,DRAW=SHOW,DRAW=PLOT,DRAW=DISPLAY,PRINT=SHOW,PRINT=DISPLAY,PRINT=LIST,PRINT=WRITE,FIND=CALCULATE,FIND=COMPUTE,FIND=FIGURE OUT,FIGURE=CALCULATE,FIGURE=WORK OUT
CALCULATE=FIGURE,CALCULATE=COMPUTE,PICK=CHOOSE,PICK=SELECT,PLAY=MAKE,CONVERT=CHANGE,CONVERT=TURN,CONVERTER=CONVERSION,CALCULATOR=PROGRAM,GAME=PROGRAM,A=THE,A=SOME,A=ONE OF THOSE,FROM=BETWEEN,TO=AND,TO=THROUGH
UP TO=TO,UP TO=UNTIL,UP TO=BELOW,TIMES=TIMES OVER,WITH=USING,WITH=HAVING,RANDOM=CHANCE,PICTURE=DRAWING,SHOW=DISPLAY,SOUND=NOISE,MAKE=CREATE,NUMBERS=DIGITS,MESSAGE=TEXT,MESSAGE=SENTENCE,QUIZ=TEST,QUIZ=GAME
QUIZ=DRILL,PRACTICE=DRILL,SORT=ORDER,SORT=ARRANGE,TEACH=PRACTICE,SONG=MELODY,KEYS=BUTTONS,LIST=TABLE,TABLE=LIST,TABLE=CHART,BY=IN STEPS OF,SECONDS=SECS,SCREEN=DISPLAY,ROLL=THROW,FLIP=TOSS,PROGRAM=APP""".replace("\n", ",").split(",")]
CANT = """SPREADSHEET/WORD PROCESSOR/OPERATING SYSTEM/COMPILER/PACMAN GAME/PAC MAN/TETRIS/CHESS GAME/MAZE/SNAKE GAME/DATABASE/WEB BROWSER/VIRUS/EMAIL PROGRAM/WEB SITE/POKER GAME/BLACKJACK GAME/CROSSWORD/SUDOKU
CHECKERS GAME/PINBALL GAME/FOOTBALL GAME/BASEBALL GAME/GOLF GAME/FLIGHT SIMULATOR/TERMINAL PROGRAM/ASSEMBLER/DISASSEMBLER/TAX PROGRAM/PAYROLL/CHAT BOT/SPELL CHECKER/TRANSLATOR/MAP/CALENDAR/SOLITAIRE GAME/PONG
DISK COPIER/PRINTER DRIVER/SPEECH PROGRAM/MOVIE PLAYER/SEARCH ENGINE/3D GAME/CUBE/FLAG/TREE/CAT/DOG/CAR PICTURE/FLOWER/HEART""".replace("\n", "/").split("/")
CHAT = {"HELLO": "HELLO/HI/HEY/HI THERE/HELLO THERE/GOOD MORNING/GOOD EVENING/HOWDY/HOW ARE YOU/HELLO COCO",
        "HELP": "HELP/HELP ME/WHAT CAN YOU DO/WHAT CAN YOU WRITE/WHAT DO YOU KNOW/WHAT CAN I ASK/WHAT KIND OF PROGRAMS DO YOU MAKE/WHICH PROGRAMS CAN YOU MAKE/WHAT PROGRAMS CAN YOU WRITE/WHAT KINDS OF PROGRAMS/LIST/LIST YOUR PROGRAMS/MENU/GIVE ME IDEAS/WHAT SHOULD I ASK/EXAMPLES/WRITE A PROGRAM/WRITE A BASIC PROGRAM/MAKE A PROGRAM/WRITE SOMETHING/WRITE CODE/SURPRISE ME",
        "THANKS": "THANK YOU/THANKS/THANKS A LOT/GOOD JOB/NICE/COOL/WOW/GREAT/THAT IS GREAT/WELL DONE/AWESOME",
        "BYE": "BYE/GOODBYE/QUIT/EXIT/SEE YOU/GOOD NIGHT/STOP/END/I AM DONE/BYE BYE",
        "WHO": "WHO ARE YOU/WHAT ARE YOU/WHAT IS YOUR NAME/ARE YOU AN AI/WHO MADE YOU/HOW DO YOU WORK/ARE YOU A ROBOT"}
SMALL = set("A AN THE TO OF ME MY I THAT WITH FOR IN ON".split())
SHAPES = [(i, k, q, act) for i, k in enumerate(KINDS) for act, l in ((0, k.things), (1, k.acts)) for q in l]
OWNER = {}
for i, k, q, act in SHAPES: OWNER[q] = i; OWNER[re.sub("^(A|AN|THE) ", "", q)] = i
FACTS = [q for f in sorted(os.listdir(os.path.join(ROOT, "topics", "facts"))) for l in open(os.path.join(ROOT, "topics", "facts", f)) if l[0] != "#"
         for q in [norm(("WHAT IS " if l[0] == "@" else "WHO WAS " if l[0] == "&" else "") + l.split(" = ")[0].split("/")[0].lstrip("@&"))]]
BY = collections.defaultdict(list)
for s in SHAPES: BY[s[0]].append(s)

def number(r, a):
    x = r.random()
    return r.randrange(1, 13) if x < .35 else r.randrange(1, 101) if x < .65 else r.choice([10, 15, 20, 25, 30, 50, 60, 75, 100, 200, 500, 1000]) if x < .85 else r.randrange(1, 10 ** r.choice([2, 3, 4]))

def numbers(q):
    """numbers and number words become #1, #2, #3, and #4 for all the rest: what encode does on the CoCo.
    They swallow the space before them."""
    n = 0
    def f(m): nonlocal n; n = min(n + 1, 4); return f"#{n}"
    return re.sub(r" (\d+|(%s)(?= |$))" % "|".join(WORDS), f, " " + q)
class T2(tok.Tok):
    def enc(s, q):
        out = []
        for w in re.split(r"(#\d)", numbers(q)):
            if w[:1] == "#": out.append(s.ix[w]); continue
            i = 0
            while i < len(w):
                for n in range(s.m, 0, -1):
                    t = s.ix.get(w[i:i + n]) if i + n <= len(w) else None
                    if t is not None: out.append(t); i += n; break
                else: i += 1                        # (digits stuck to letters: skipped, as on the CoCo)
        return out
KEYS = {i: l.split(" ", 1)[1].strip().upper().split("/") for l in open(os.path.join(HERE, "words.txt")) if l[0] != "#" for i, k in enumerate(KINDS) if k.name == l.split(" ", 1)[0]}
assert len(KEYS) == len(KINDS)
FRAMES = """{k}/{k}/{k} PROGRAM/A {k} PROGRAM/{k} GAME/SOMETHING WITH {k}/SOMETHING ABOUT {k}/SOMETHING THAT DOES {k}/I WANT {k}/I NEED {k}/I NEED HELP WITH {k}/HELP ME WITH {k}/CAN YOU DO {k}/DO {k}/MAKE {k}/WRITE {k}/SHOW {k}
A PROGRAM ABOUT {k}/A PROGRAM WITH {k}/WRITE A PROGRAM WITH {k}/HOW ABOUT {k}/WHAT ABOUT {k}/HOW MANY {k}/WHAT IS {k}/WHAT IS THE {k}/I LIKE {k}/I LOVE {k}/MY KIDS LIKE {k}/PROGRAM FOR {k}/THE COCO SHOULD DO {k}
MY SON WANTS {k}/MY DAUGHTER NEEDS {k}/TEACH ME {k}/TEACH MY KID {k}/PRACTICE {k}/A LITTLE {k} THING/{k} FOR MY SON/{k} FOR KIDS/{k} FOR THE CLASS/{k} FOR A PARTY/GET {k}/GIVE US {k}/SEE {k}/I WANT TO SEE {k}/I WANT TO DO {k}/FOR A BOARD GAME {k}/HOW MANY {k} ARE THERE/SEE HOW {k}/MAKE THE COMPUTER {k}/THE COMPUTER DOES {k}
WORK WITH {k}/USE {k}/TRY {k}/LOOK AT {k}/HAVE THE COMPUTER DO {k}/IS THERE A PROGRAM FOR {k}/CAN I GET {k}/{k} ON MY COCO/WRITE ME SOME {k}/FIGURE OUT {k}/{k} WITH {n}/{n} {k}/{k} UP TO {n}/{k} {n}/{k} OF {n}""".replace("\n", "/").split("/")
MAIN = {"SQUARES": 0, "TIMESTAB": 0, "BOX": 1, "CIRCLE": 1}     # which number a lone one is; else the first

def loose(r):
    """a key word in a frame"""
    i = r.randrange(len(KINDS)); k = KINDS[i]; plan = ["#D"] * len(k.args); q = r.choice(FRAMES); w = r.choice(KEYS[i])
    nums = [j for j, a in enumerate(k.args) if not a.color]
    if k.name in ("COUNT", "GUESS", "RANDOM", "COUNTDWN") or not nums: q = re.sub(" (WITH|OF|UP TO) \\{n\\}| \\{n\\}|\\{n\\} ", "", q)
    q = q.replace("{k}", w)
    if r.random() < .5 and re.search(" (NEEDS|WANT|NEED|WITH|ABOUT|DO|SEE) ", q): q = re.sub(" (NEEDS|WANT|NEED|WITH|ABOUT|DO|SEE) ", lambda m: m[0] + r.choice(["A ", "SOME ", "THE ", "MY "]), q, count=1)
    col = [(c, v) for v in HUES for c in HUES[v] if f" {c} " in f" {w} "]
    if k.args and k.args[0].color:
        if col: plan[0] = f"#={max(col, key=lambda c: len(c[0]))[1]}"
        elif r.random() < .4: v = r.choice([v for v in HUES if v >= k.args[0].lo]); q = q.replace(w, r.choice(HUES[v]) + " " + w); plan[0] = f"#={v}"
    if "{n}" in q:
        before = len(re.findall("#", numbers(norm(q.split("{n}")[0])))); q = q.replace("{n}", str(number(r, None))); plan[MAIN.get(k.name, nums[0])] = f"#{before + 1}" if before < 3 else "#D"
    if r.random() < .1: q += " " + r.choice(AFTER)
    return norm(q)[:60].strip(), ["#K" + k.name] + plan

def request(r):
    """(what is typed, the plan)"""
    i, k, q, act = r.choice(BY[r.randrange(len(KINDS))]); plan = ["#D"] * len(k.args)
    if r.random() < .4:                          # other words for the same thing
        can = [(a, b) for a, b in SAME if f" {a} " in f" {q} "]
        if can: a, b = r.choice(can); p = f" {q} ".replace(f" {a} ", f" {b} ", 1).strip(); q = p if OWNER.get(p, i) == i else q
    if not act and r.random() < .3: p = re.sub("^(A|AN|THE) ", "", q); q = p if OWNER.get(p, i) == i else q
    if r.random() < .15: q = " ".join(w for w in q.split() if w not in SMALL or r.random() < .4) or q
    if r.random() < .8: q = r.choice(ACT if act else THING) + " " + q
    if r.random() < .15: q += " " + r.choice(AFTER)
    if r.random() < .15:
        w = q.split(); j = r.randrange(len(w)); w.insert(j, r.choice(corpus.MID)); q = " ".join(w)
    if r.random() < .07 and len(q) > 8:          # a typing slip, not in a number
        j = r.randrange(1, len(q) - 1)
        if not re.search(r"[{}0-9]", q[max(0, j - 2):j + 3]): q = r.choice([q[:j] + q[j + 1:], q[:j] + q[j] + q[j:], q[:j] + q[j + 1] + q[j] + q[j + 2:]])
    q = q.replace("{w}", " ".join(noun(r) if r.random() < .5 else r.choice(corpus.NAMES + corpus.LIKES + ["HELLO", "HI", "GOOD MORNING", "I LOVE MY COCO", "HELLO WORLD"]) for _ in range(r.choice([1, 1, 2]))))
    out = ""
    for w in re.split(r"(\{\d\})", q):
        m = re.fullmatch(r"\{(\d)\}", w)
        if m:
            a = int(m[1]) - 1
            if k.args[a].color: v = r.choice([v for v in HUES if v >= k.args[a].lo]); w = r.choice(HUES[v]); plan[a] = f"#={v}"
            else:
                n = numbers(norm(out)).count("#") + 1; plan[a] = f"#{n}" if n < 4 else "#D"
                w = r.choice(list(WORDS)) if r.random() < .15 else str(number(r, k.args[a]))
        out += w
    return norm(out)[:60].strip(), ["#K" + k.name] + plan

def sample(r):
    x = r.random()
    if x < .56: return request(r)
    if x < .86: return loose(r)
    if x < .91:
        a = r.choice(list(CHAT)); q = r.choice(CHAT[a].split("/")); return norm(loosen(r, q) if r.random() < .25 and a not in ("HELP", "BYE") else q)[:60], ["#R" + a]
    if x < .95: q = r.choice(FACTS)
    else:
        t = r.choice(CANT) if r.random() < .6 else noun(r); f = r.random()
        q = r.choice(THING) + " A " + t if f < .7 else r.choice(ACT) + " " + r.choice(["DRAW A ", "PLAY ", "", "MAKE A ", "DO "]) + t
        if f > .7 and re.search("GAME|PROGRAM", t): q = "WRITE A " + t
    return norm(q)[:60].strip(), ["#RNO"]

def vocab():
    r = random.Random(0); c = type("C", (), {"sample": staticmethod(lambda r: (re.sub(r"#\d", "", numbers(sample(r)[0])).strip() or "A",))}); sys.modules["corpus"] = c
    tok.build(n=60000); import json                   # makes 256; the least useful give way to SPECIAL
    p = json.load(open(tok.VOCAB)); p = [x for x in p if "#" not in x and not re.search(r"\d", x)][:256 - len(SPECIAL)] + SPECIAL; json.dump(p, open(tok.VOCAB, "w"), indent=0)

def ids(t, q, plan): return [1] + t.enc(q)[:33] + [2] + [t.ix[p] for p in plan] + [0]
def score():
    from sim import Sim
    s = Sim(BRAIN); s.t = T2(); r = random.Random(4242); bad = []; ok = n = 0
    def ask(q): return s.ask(q)
    for i, k, q, act in SHAPES:
        if "{" in q: continue
        n += 1; g = ask(q); w = "".join(["#K" + k.name] + ["#D"] * len(k.args)); ok += g == w
        if g != w: bad.append(f"{q} -> {g}, not {w}")
    c = collections.Counter(); m = 0
    while m < 1500:
        q, p = sample(r); g = ask(q); m += 1; t = "plans" if p[0][1] == "K" else "replies"; c[t] += 1; c[t + "+"] += g == "".join(p)
        if g != "".join(p): bad.append(f"{q} -> {g}, not {''.join(p)}")
    print(f"as written {ok}/{n}   made up: plans {c['plans+']}/{c['plans']}, replies {c['replies+']}/{c['replies']}   peak {s.peak} wraps {s.wraps}"); print("\n".join("   " + b for b in bad[:25]))

def held(name="held.txt"):
    """requests written by hand and never trained on"""
    from sim import Sim
    s = Sim(BRAIN); s.t = T2(); n = ok = kind = 0
    for l in open(os.path.join(HERE, name)):
        if l[0] == "#" or not l.strip(): continue
        q, w = l.strip().split(" = "); q = norm(q)[:60].strip(); 
        if q in OWNER: print("   (trained on, left out:", q + ")"); continue
        g = s.ask(q); n += 1; w = ["#" + x for x in w.split()]; ok += g == "".join(w); kind += g.startswith(w[0]) and g[len(w[0]):][:1] in ("", "#")
        if g != "".join(w): print("  ", q, "->", g, "not", "".join(w))
    print(f"{name}: unseen, by hand: {ok} of {n} exactly right, {kind} the right kind")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["show"]:
        r = random.Random(3)
        for _ in range(40): print(*sample(r))
        sys.exit()
    if a[:1] == ["score"]: score()
    if a[:1] in (["score"], ["held"]): held(*a[1:]); sys.exit()
    import torch, model, importlib.util
    sp = importlib.util.spec_from_file_location("tl", os.path.join(ROOT, "topics", "learn.py")); T = importlib.util.module_from_spec(sp); sp.loader.exec_module(T)
    steps = a[0] if a else "20000"; peak = a[1] if len(a) > 1 else "5e-3"; again = len(a) > 2
    torch.set_num_threads(1); torch.manual_seed(1 + int(os.environ.get("SEED", 0))); T.build(); m = model.GPT()
    if again: m.load_state_dict(torch.load(BRAIN))
    elif not os.environ.get("BRAIN"): vocab()
    t = T2(); r = random.Random(100 + again + int(os.environ.get("SEED", 0))); n = 300000; X = np.zeros((n, 67), np.uint8)
    for i in range(n):
        q, p = sample(r); s = ids(t, q, p); X[i, 0] = s.index(2); X[i, 1] = len(s); X[i, 2:2 + len(s)] = s
    with tempfile.TemporaryDirectory() as d:
        X.tofile(d + "/x"); T.save(m, d + "/p"); print("mean length", X[:, 1].mean(), flush=True)
        subprocess.run([T.BIN, d + "/p", d + "/x", steps, peak, str(int(again))], check=True); T.load(m, d + "/p"); torch.save(m.state_dict(), BRAIN)
