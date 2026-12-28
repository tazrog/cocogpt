"""lessons.py -- what a topic's brain learns, from facts/NAME.txt.

A line is QUESTION/QUESTION/... = ANSWER. Short forms:
  @A STAR    what is a star, tell me about a star, explain...
  &ZEUS      who was Zeus, tell me about Zeus...; also by last name, if only one fact has it
Lessons(name).sample(rng) returns one (question, answer), as train/corpus.py's sample does.
`python lessons.py` checks every file.
"""
import collections, os, random, re, sys
from topics import *
import corpus
from corpus import norm, noun, loosen, NAMES

WHAT = ["WHAT IS {}", "TELL ME ABOUT {}", "{}", "EXPLAIN {}", "WHAT DO YOU KNOW ABOUT {}", "WHATS {}", "DESCRIBE {}", "WHAT WAS {}"]
MANY = ["WHAT ARE {}", "TELL ME ABOUT {}", "{}", "EXPLAIN {}", "WHAT DO YOU KNOW ABOUT {}", "WHAT WERE {}", "DESCRIBE {}", "WHAT IS {}"]
WHO = ["WHO WAS {}", "WHO IS {}", "TELL ME ABOUT {}", "{}", "WHAT DO YOU KNOW ABOUT {}", "WHO WAS {} REALLY", "WHAT DID {} DO"]
WHOS = ["WHO WERE {}", "WHO ARE {}", "TELL ME ABOUT {}", "{}", "WHAT DO YOU KNOW ABOUT {}", "WHAT DID {} DO"]
SMALL = set("""WHAT WHO WHEN WHERE WHY HOW IS ARE WAS WERE DO DOES DID THE A AN OF TO IN ON FOR AND ME I YOU ABOUT TELL MANY MUCH HAVE HAS
    WROTE MADE INVENTED FIRST NAME EXPLAIN DESCRIBE KNOW MAKE BIG LONG OLD FAR CAN USE GET THERE""".split())
UNKQ = ["WHAT IS {}", "WHAT IS A {}", "TELL ME ABOUT {}", "TELL ME ABOUT THE {}", "WHO WAS {}", "WHO IS {}", "WHO INVENTED {}", "WHEN WAS {}",
        "WHERE IS {}", "HOW DOES {} WORK", "WHY IS {} IMPORTANT", "{}", "WHAT DOES {} DO", "HOW MANY {} ARE THERE", "WHO WROTE {}", "WHAT IS THE {}"]

# the same thing asked in other words
SAME = [tuple(x.split("=")) for x in """WHO INVENTED=WHO CREATED,WHO INVENTED=WHO MADE,WHO INVENTED=WHO DISCOVERED,WHO INVENTED=WHO BUILT,WHO INVENTED=WHO THOUGHT OF
WHO WROTE=WHO IS THE AUTHOR OF,WHO WROTE=WHO WAS THE AUTHOR OF,WHO WROTE=WHO CREATED,WHO WROTE=WHO COMPOSED,WHO PAINTED=WHO MADE,WHO PAINTED=WHO DID
WHO PAINTED=WHO CREATED,WHO MADE=WHO CREATED,WHO MADE=WHO BUILT,WHO BUILT=WHO MADE,WHO WAS=WHO IS,WHO FOUND=WHO DISCOVERED,WHO SHOT=WHO KILLED,WHO KILLED=WHO SLEW
HOW DO I=HOW CAN I,HOW DO I=HOW DO YOU,HOW DO I=HOW TO,HOW DO I=WHAT IS THE WAY TO,HOW MANY=WHAT NUMBER OF,ARE THERE=EXIST,DO I HAVE=ARE IN A PERSON,DO I HAVE=DOES A PERSON HAVE
THE BIGGEST=THE LARGEST,BIGGEST=LARGEST,THE HIGHEST=THE TALLEST,THE SMALLEST=THE TINIEST,THE FASTEST=THE QUICKEST,FARTHEST=MOST DISTANT,HOW BIG=HOW LARGE,HOW FAST=HOW QUICK,HOW FAR=HOW DISTANT
WHEN WAS=WHAT YEAR WAS,WHEN DID=WHAT YEAR DID,WHEN DID=IN WHAT YEAR DID,WHEN WAS=IN WHAT YEAR WAS,WHEN WAS=WHAT DATE WAS,COME OUT=ARRIVE,COME OUT=APPEAR,COME OUT=GET RELEASED
WHY IS=HOW COME,WHY DO=HOW COME,WHAT CAUSES=WHY ARE THERE,WHAT CAUSES=WHAT MAKES,WHAT DOES=EXPLAIN WHAT DOES,WHERE IS=WHERE CAN I FIND,WHERE IS=WHERE CAN I SEE
START=BEGIN,BEGIN=START,END=FINISH,END=STOP,CLEAR=ERASE,CLEAR=WIPE,SHOW=SEE,SEE=SHOW,LOAD=READ,SAVE=STORE,WORK=FUNCTION,EAT=LIKE TO EAT,CALLED=NAMED,PICTURE=IMAGE
THE FIRST PRESIDENT=OUR FIRST PRESIDENT,THE GOD OF=GOD OF,IN THE BODY=IN A HUMAN,CHIP=CIRCUIT,MOUNTAIN=PEAK,WHICH=WHAT,WHAT=WHICH,TELL ME ABOUT=TALK ABOUT,TELL ME ABOUT=SAY SOMETHING ABOUT
TELL ME ABOUT=TEACH ME ABOUT,TELL ME ABOUT=GIVE ME FACTS ABOUT,TELL ME ABOUT=I WANT TO LEARN ABOUT""".replace("\n", ",").split(",")]
# anything else about a thing it knows gets the one fact it has
ABOUT = ["HOW BIG IS {}", "HOW HOT IS {}", "HOW OLD IS {}", "WHERE IS {}", "WHEN WAS {}", "WHY IS {} FAMOUS", "WHAT ABOUT {}", "WHY {}", "HOW DOES {} WORK",
         "WHAT IS INSIDE {}", "WHAT IS SPECIAL ABOUT {}", "WHAT DOES {} DO", "WHO MADE {}", "IS {} GOOD", "WHAT HAPPENED WITH {}", "WHAT IS {} MADE OF",
         "WHY IS {} IMPORTANT", "HOW IS {}", "ANYTHING ABOUT {}", "WHAT IS {} FOR", "WHERE CAN I SEE {}", "DO YOU KNOW {}", "HAVE YOU HEARD OF {}", "WHAT WAS {} LIKE"]
MEN = ["WHEN DID {} LIVE", "WHY IS {} FAMOUS", "WHAT ABOUT {}", "WHERE WAS {} FROM", "WHAT IS {} KNOWN FOR", "WHAT WAS {} FAMOUS FOR", "WHAT HAPPENED TO {}", "HOW DID {} DIE",
       "DO YOU KNOW {}", "HAVE YOU HEARD OF {}", "ANYTHING ABOUT {}", "WHEN WAS {} BORN", "WHAT DID {} MAKE", "WHAT DID {} WRITE", "WHY DO WE REMEMBER {}", "HOW DID {} BECOME FAMOUS"]

def expand(q):
    """[(question, was it only derived?)]"""
    k, s = q[0], q[1:]
    if k == "@":
        many = s.endswith("S") and not s.startswith(("A ", "AN ", "THE ")) and not s.endswith(("US", "SS", "IS", "ICS"))
        out = [(f.format(s), False) for f in (MANY if many else WHAT)]
        b = re.sub("^(A|AN|THE) ", "", s)
        return out + ([(b, True), ("WHAT IS " + b, True)] if b != s else [])
    if k == "&":
        two = " AND " in s or s.startswith("THE ") and s.endswith(("S", "MAYA", "INCA"))
        out = [(f.format(s), False) for f in (WHOS if two else WHO)]; w = s.split()
        if 2 <= len(w) <= 4 and not {"THE", "OF", "AND"} & set(w) and len(w[-1]) > 3: out += [(f.format(w[-1]), True) for f in WHO[:5]]
        return out
    return [(q, False)]

def load(name):
    """[(questions, answer)], each question belonging to one fact only"""
    facts = []; owner = collections.defaultdict(list)
    for l in open(os.path.join(HERE, "facts", name.lower() + ".txt")):
        l = l.strip()
        if not l or l[0] == "#": continue
        q, a = l.split(" = ", 1); i = len(facts); facts.append(([], a.strip()))
        for x in q.split("/"):
            for y, soft in expand(x.strip()): owner[norm(y)].append((i, soft))
    for q, own in owner.items():
        hard = {i for i, soft in own if not soft}; who = hard or {i for i, _ in own}
        if len(hard) > 1: raise SystemExit(f"{name}: {q!r} has two answers: " + " / ".join(facts[i][1] for i in hard))
        if len(who) == 1: facts[who.pop()][0].append(q)
    return facts

class Lessons:
    def __init__(s, name):
        s.t = t = BY[name]; s.facts = load(name); n = t.title
        s.owner = {q: i for i, (qs, _) in enumerate(s.facts) for q in qs}; s.names = [[] for _ in s.facts]; s.keys = collections.defaultdict(set)
        lines = [l for l in open(os.path.join(HERE, "facts", name.lower() + ".txt")) if l.strip() and l[0] != "#"]
        for i, l in enumerate(lines):
            for x in l.split(" = ", 1)[0].split("/"):
                x = x.strip(); k = norm(x[1:])
                if x[0] in "@&" and not x.startswith("@THE CAPITAL"):
                    s.names[i].append((ABOUT if x[0] == "@" else MEN, k)); w = k.split()
                    if x[0] == "&" and s.owner.get("WHO WAS " + w[-1]) == i: s.names[i].append((MEN, w[-1]))
        for q, i in s.owner.items(): s.keys[s.bare(q)].add(i)
        s.words = {w for qs, _ in s.facts for q in qs for w in q.split()} - SMALL
        s.idk = [f"I ONLY KNOW ABOUT {n}.", "I DO NOT KNOW THAT. TRY ANOTHER TOPIC."]
        eg = ["TRY: " + a + "?" for a in t.ask]
        s.chat = [
            (["HELLO", "HI", "HEY", "HI THERE", "HELLO THERE", "GOOD MORNING", "GOOD EVENING", "HOWDY", "GREETINGS"], [f"HELLO! ASK ME ABOUT {n}."]),
            (["HOW ARE YOU", "HOW ARE YOU TODAY", "HOW DO YOU FEEL", "ARE YOU OK"], ["I AM FINE. ALL MY BITS ARE IN ORDER."]),
            (["WHO ARE YOU", "WHAT IS YOUR NAME", "WHAT ARE YOU", "ARE YOU AN AI", "ARE YOU A ROBOT", "WHATS YOUR NAME"], ["I AM COCOGPT, A TINY AI IN 64K."]),
            (["HELP", "WHAT CAN I ASK", "WHAT CAN YOU DO", "WHAT DO YOU KNOW", "WHAT SHOULD I ASK", "WHAT CAN I ASK YOU", "WHAT TOPIC IS THIS",
              "WHAT IS THIS TOPIC", "ASK ME SOMETHING", "TELL ME SOMETHING", "WHAT ELSE DO YOU KNOW"], eg),
            (["THANK YOU", "THANKS", "THANKS A LOT", "GOOD JOB", "NICE", "COOL", "WOW", "GREAT"], ["YOU ARE WELCOME!"]),
            (["BYE", "GOODBYE", "SEE YOU LATER", "GOOD NIGHT", "SEE YOU", "QUIT"], ["GOODBYE! COME BACK SOON."]),
            (["HOW DO I CHANGE TOPIC", "HOW DO I CHANGE THE TOPIC", "CHANGE TOPIC", "NEW TOPIC", "ANOTHER TOPIC", "MENU", "HOW DO I GET THE MENU",
              "OTHER TOPICS", "I WANT ANOTHER TOPIC"], ["PRESS BREAK FOR THE TOPIC MENU."]),
        ]
        s.other = []                      # questions for the other topics, with no word of this one's
        for o in TOPICS:
            if o.name not in ("GENERAL", name):
                s.other += [q for qs, _ in load(o.name) for q in qs if not s.words & set(q.split()) and len(q.split()) > 1]
        chat = {q for qs, _ in s.chat for q in qs}; s.other = sorted(set(s.other) - chat)
    @staticmethod
    def bare(q): return " ".join(w for w in q.split() if w not in SMALL or w in ("FIRST", "LONG", "BIG", "OLD", "FAR"))
    def reword(s, r, i, q):
        """the same question in other words, if no other fact would answer that"""
        x = r.random(); p = q
        if x < .45:
            for _ in range(r.choice([1, 1, 2])):
                can = [(a, b) for a, b in SAME if f" {a} " in f" {p} "]
                if can: a, b = r.choice(can); p = f" {p} ".replace(f" {a} ", f" {b} ", 1).strip()
        elif x < .75 and s.names[i]:
            f, n = r.choice(s.names[i]); p = r.choice(f).format(n)
        else:                                          # only the words that matter, and some of the others
            k = s.bare(q)
            if k and len(s.keys[k]) == 1: p = " ".join(w for w in q.split() if w in k.split() or r.random() < .4)
        p = norm(p)
        return p if s.owner.get(p, i) == i and p else q
    def sample(s, r):
        x = r.random(); slip = False
        if x < .80:
            i = r.randrange(len(s.facts)); qs, a = s.facts[i]; q = r.choice(qs); slip = True
            if r.random() < .5: q = s.reword(r, i, q)
            if r.random() < .3: q = loosen(r, q)
        elif x < .88:
            qs, a = r.choice(s.chat); q, a = r.choice(qs), r.choice(a)
            if r.random() < .3: q = loosen(r, q)
        else:
            q = r.choice(s.other) if x < .94 else r.choice(r.choice([UNKQ, UNKQ, ABOUT, MEN])).format(noun(r) if r.random() < .85 else noun(r) + " " + noun(r))
            if s.words & set(q.split()): return s.sample(r)
            a = r.choice(s.idk)
        if slip and r.random() < .08 and len(q) > 6:
            i = r.randrange(1, len(q) - 1)
            q = r.choice([q[:i] + q[i + 1:], q[:i] + q[i] + q[i:], q[:i] + q[i + 1] + q[i] + q[i + 2:]])
        return norm(q)[:60].strip(), a

if __name__ == "__main__":
    for t in TOPICS[1:]:
        L = Lessons(t.name); known = {q for qs, _ in L.facts for q in qs}
        longest = max((a for _, a in L.facts), key=len)
        miss = [a for a in t.ask if a not in known]
        print(f"{t.name:8s} {len(L.facts):3d} facts {len(known):4d} questions {len(L.other):5d} others  longest answer {len(longest)}", "NOT KNOWN: " + str(miss) if miss else "")
