"""lessons.py -- what the CoCo Nano version learns: whole conversations.

dialogue(rng) returns [(question, answer), ...]. It uses the 64K version's
corpus (../train/corpus.py), general knowledge from the tables below, and
things the user said earlier in the same conversation.
"""
import os, sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "train"))
import corpus
from corpus import norm, noun, loosen, NAMES, COLORS, FOODS

SWAP = {"MY BRAIN FITS IN 64K.": "MY BRAIN LIVES IN EXTENDED MEMORY.",
        "I AM VERY SMALL. MY BRAIN FITS IN 64K.": "I AM SMALL, BUT I USE EXTENDED MEMORY.",
        "I HAVE ABOUT 35 THOUSAND WEIGHTS. THAT IS TINY.": "I HAVE ABOUT 120 THOUSAND WEIGHTS.",
        "I AM SORRY. MY BRAIN IS ONLY 64K.": "I AM SORRY. MY BRAIN IS SMALL.",
        "I AM RIGHT HERE, IN 64K OF MEMORY.": "I AM RIGHT HERE, IN THE COCO NANO.",
        "I LIVE IN THE MEMORY OF THIS COCO.": "I LIVE IN THE MEMORY OF THE COCO NANO.",
        "PRESS CLEAR TO MAKE ME FASTER.": "I ALREADY RUN AT DOUBLE SPEED.",
        "I DREAM OF MORE MEMORY.": "I DREAM OF EVEN MORE MEMORY."}
QA = [(q, [SWAP.get(x, x) for x in a]) for q, a in corpus.QA + corpus.COCO]

pairs = lambda s: [tuple(x.strip().split("=")) for x in s.replace("\n", ",").split(",") if x.strip()]
CAPITAL = pairs("""FRANCE=PARIS,ENGLAND=LONDON,SPAIN=MADRID,ITALY=ROME,GERMANY=BERLIN,PORTUGAL=LISBON,GREECE=ATHENS
IRELAND=DUBLIN,SCOTLAND=EDINBURGH,WALES=CARDIFF,NORWAY=OSLO,SWEDEN=STOCKHOLM,FINLAND=HELSINKI,DENMARK=COPENHAGEN
POLAND=WARSAW,AUSTRIA=VIENNA,HUNGARY=BUDAPEST,RUSSIA=MOSCOW,UKRAINE=KYIV,TURKEY=ANKARA,EGYPT=CAIRO,KENYA=NAIROBI
JAPAN=TOKYO,CHINA=BEIJING,INDIA=NEW DELHI,THAILAND=BANGKOK,VIETNAM=HANOI,AUSTRALIA=CANBERRA,NEW ZEALAND=WELLINGTON
CANADA=OTTAWA,MEXICO=MEXICO CITY,CUBA=HAVANA,BRAZIL=BRASILIA,ARGENTINA=BUENOS AIRES,CHILE=SANTIAGO,PERU=LIMA
BELGIUM=BRUSSELS,ICELAND=REYKJAVIK,IRAN=TEHRAN,IRAQ=BAGHDAD
TEXAS=AUSTIN,OHIO=COLUMBUS,FLORIDA=TALLAHASSEE,GEORGIA=ATLANTA,ALASKA=JUNEAU,HAWAII=HONOLULU,MAINE=AUGUSTA
UTAH=SALT LAKE CITY,NEVADA=CARSON CITY,OREGON=SALEM,CALIFORNIA=SACRAMENTO,ARIZONA=PHOENIX,COLORADO=DENVER
KANSAS=TOPEKA,IOWA=DES MOINES,INDIANA=INDIANAPOLIS,ILLINOIS=SPRINGFIELD,MICHIGAN=LANSING,WISCONSIN=MADISON
MINNESOTA=SAINT PAUL,TENNESSEE=NASHVILLE,VIRGINIA=RICHMOND,ALABAMA=MONTGOMERY,NEW YORK=ALBANY,VERMONT=MONTPELIER""")
SOUND = pairs("""COW=MOO,DOG=WOOF,CAT=MEOW,DUCK=QUACK,PIG=OINK,SHEEP=BAA,FROG=RIBBIT,LION=ROAR,OWL=HOOT,BEE=BUZZ
MOUSE=SQUEAK,SNAKE=HISS,ROOSTER=COCK A DOODLE DOO,HORSE=NEIGH,CROW=CAW,WOLF=HOWL,TURKEY=GOBBLE,ROBOT=BEEP""")
OPP = pairs("""HOT=COLD,BIG=SMALL,UP=DOWN,FAST=SLOW,DAY=NIGHT,GOOD=BAD,HAPPY=SAD,OLD=NEW,HIGH=LOW,LIGHT=DARK,OPEN=CLOSED
YES=NO,LEFT=RIGHT,WET=DRY,HARD=SOFT,FULL=EMPTY,RICH=POOR,EARLY=LATE,LOUD=QUIET,ON=OFF,IN=OUT,START=STOP,BLACK=WHITE,LONG=SHORT""")
WHATIS = pairs("""MERCURY=MERCURY IS THE PLANET CLOSEST TO THE SUN.,VENUS=VENUS IS THE HOTTEST PLANET.
MARS=MARS IS THE RED PLANET.,JUPITER=JUPITER IS THE BIGGEST PLANET.,SATURN=SATURN IS THE PLANET WITH BIG RINGS.
URANUS=URANUS IS A COLD PLANET THAT SPINS ON ITS SIDE.,NEPTUNE=NEPTUNE IS THE PLANET FARTHEST FROM THE SUN.
PLUTO=PLUTO IS A DWARF PLANET.,THE EARTH=THE EARTH IS OUR HOME PLANET.,EARTH=THE EARTH IS OUR HOME PLANET.
A STAR=A STAR IS A HOT BALL OF GAS THAT SHINES.,A COMET=A COMET IS A BALL OF ICE WITH A TAIL.
GRAVITY=GRAVITY PULLS THINGS DOWN TO THE GROUND.,AN ATOM=AN ATOM IS A TINY PIECE OF MATTER.,WATER=WATER IS WET. IT IS MADE OF H2O.
ICE=ICE IS FROZEN WATER.,RAIN=RAIN IS WATER THAT FALLS FROM CLOUDS.,SNOW=SNOW IS FROZEN WATER FROM CLOUDS.
A CLOUD=A CLOUD IS MADE OF TINY DROPS OF WATER.,THUNDER=THUNDER IS THE SOUND OF LIGHTNING.,WIND=WIND IS MOVING AIR.
FIRE=FIRE IS HOT AND GIVES LIGHT.,A VOLCANO=A VOLCANO IS A MOUNTAIN THAT CAN ERUPT.,A RIVER=A RIVER IS WATER THAT FLOWS TO THE SEA.
AN ISLAND=AN ISLAND IS LAND WITH WATER ALL AROUND.,A DESERT=A DESERT IS A VERY DRY PLACE.,GOLD=GOLD IS A YELLOW METAL.
IRON=IRON IS A STRONG METAL.,A MAGNET=A MAGNET PULLS ON IRON.,ELECTRICITY=ELECTRICITY IS MOVING CHARGE. I RUN ON IT!
A TREE=A TREE IS A TALL PLANT WITH A TRUNK.,A FLOWER=A FLOWER IS THE PRETTY PART OF A PLANT.,A BEE=A BEE IS AN INSECT THAT MAKES HONEY.
A SPIDER=A SPIDER HAS EIGHT LEGS AND SPINS WEBS.,A WHALE=A WHALE IS A HUGE ANIMAL OF THE SEA.,A SHARK=A SHARK IS A FISH WITH MANY TEETH.
AN ELEPHANT=AN ELEPHANT IS THE BIGGEST LAND ANIMAL.,A PENGUIN=A PENGUIN IS A BIRD THAT SWIMS BUT CAN NOT FLY.
A BAT=A BAT IS AN ANIMAL THAT FLIES AT NIGHT.,A COW=A COW IS A FARM ANIMAL THAT GIVES MILK.,A FROG=A FROG IS A SMALL ANIMAL THAT HOPS.
A DOG=A DOG IS A GOOD FRIEND TO PEOPLE.,A CAT=A CAT IS A PET THAT PURRS.,A HORSE=A HORSE IS AN ANIMAL YOU CAN RIDE.
A DINOSAUR=DINOSAURS LIVED LONG AGO. THEY ARE GONE NOW.,A DRAGON=A DRAGON IS A MAKE BELIEVE ANIMAL THAT BREATHES FIRE.
A TRIANGLE=A TRIANGLE HAS THREE SIDES.,A SQUARE=A SQUARE HAS FOUR EQUAL SIDES.,A CIRCLE=A CIRCLE IS PERFECTLY ROUND.
A BIT=A BIT IS A 0 OR A 1.,A BYTE=A BYTE IS EIGHT BITS.,A KILOBYTE=A KILOBYTE IS 1024 BYTES.,A MEGABYTE=A MEGABYTE IS 1024 KILOBYTES.
RAM=RAM IS MEMORY YOU CAN READ AND WRITE.,ROM=ROM IS MEMORY YOU CAN ONLY READ.,A COMPUTER=A COMPUTER IS A MACHINE THAT FOLLOWS A PROGRAM.
A PROGRAM=A PROGRAM IS A LIST OF STEPS FOR A COMPUTER.,A BUG=A BUG IS A MISTAKE IN A PROGRAM.,A LOOP=A LOOP RUNS THE SAME STEPS AGAIN.
AN FPGA=AN FPGA IS A CHIP YOU CAN REWIRE. THE NANO USES ONE.,HEX=HEX COUNTS BY SIXTEENS. IT USES 0 TO 9 AND A TO F.
BINARY=BINARY COUNTS WITH ONLY 0 AND 1.,EXTENDED MEMORY=THE NANO HAS 8 MEGABYTES OF EXTENDED MEMORY. MY BRAIN IS THERE.
A PIANO=A PIANO HAS 88 KEYS.,A GUITAR=A GUITAR HAS SIX STRINGS.,BREAD=BREAD IS BAKED FROM FLOUR.,CHEESE=CHEESE IS MADE FROM MILK.
CHESS=CHESS IS A GAME WITH KINGS AND QUEENS.,A BOOK=A BOOK IS FULL OF WORDS AND IDEAS.,A CLOCK=A CLOCK TELLS THE TIME.""")
EXACT = [
 (["HOW MANY DAYS IN A WEEK", "HOW MANY DAYS ARE IN A WEEK"], "THERE ARE 7 DAYS IN A WEEK."),
 (["HOW MANY DAYS IN A YEAR", "HOW MANY DAYS ARE IN A YEAR"], "THERE ARE 365 DAYS IN MOST YEARS."),
 (["HOW MANY MONTHS IN A YEAR", "HOW MANY MONTHS ARE IN A YEAR"], "THERE ARE 12 MONTHS IN A YEAR."),
 (["HOW MANY HOURS IN A DAY", "HOW MANY HOURS ARE IN A DAY"], "THERE ARE 24 HOURS IN A DAY."),
 (["HOW MANY MINUTES IN AN HOUR", "HOW MANY MINUTES ARE IN AN HOUR"], "THERE ARE 60 MINUTES IN AN HOUR."),
 (["HOW MANY PLANETS ARE THERE", "HOW MANY PLANETS", "NAME THE PLANETS"], "THERE ARE EIGHT PLANETS AROUND THE SUN."),
 (["HOW MANY LEGS DOES A SPIDER HAVE", "HOW MANY LEGS HAS A SPIDER"], "A SPIDER HAS EIGHT LEGS."),
 (["HOW MANY LEGS DOES AN INSECT HAVE", "HOW MANY LEGS DOES A BEE HAVE"], "AN INSECT HAS SIX LEGS."),
 (["HOW MANY LEGS DOES A DOG HAVE", "HOW MANY LEGS DOES A CAT HAVE"], "IT HAS FOUR LEGS."),
 (["HOW MANY STATES ARE THERE", "HOW MANY STATES IN THE USA"], "THE USA HAS 50 STATES."),
 (["WHAT IS THE CAPITAL OF THE USA", "WHAT IS THE CAPITAL OF AMERICA", "CAPITAL OF THE USA"], "WASHINGTON IS THE CAPITAL OF THE USA."),
 (["WHO WAS THE FIRST PRESIDENT", "WHO WAS GEORGE WASHINGTON"], "GEORGE WASHINGTON WAS THE FIRST PRESIDENT OF THE USA."),
 (["WHO WALKED ON THE MOON FIRST", "WHO WAS NEIL ARMSTRONG", "WHO WAS THE FIRST MAN ON THE MOON"], "NEIL ARMSTRONG WAS FIRST ON THE MOON."),
 (["WHO INVENTED THE TELEPHONE", "WHO INVENTED THE PHONE"], "ALEXANDER BELL INVENTED THE TELEPHONE."),
 (["WHO INVENTED THE AIRPLANE", "WHO MADE THE FIRST AIRPLANE"], "THE WRIGHT BROTHERS FLEW FIRST IN 1903."),
 (["WHO WROTE HAMLET", "WHO WAS SHAKESPEARE", "WHO WROTE ROMEO AND JULIET"], "SHAKESPEARE WROTE HAMLET AND ROMEO AND JULIET."),
 (["WHO WAS EINSTEIN", "TELL ME ABOUT EINSTEIN"], "EINSTEIN WAS A GREAT SCIENTIST OF SPACE AND TIME."),
 (["WHO WAS ALAN TURING", "WHO WAS TURING"], "ALAN TURING HELPED INVENT THE COMPUTER."),
 (["WHAT IS THE BIGGEST PLANET", "WHICH PLANET IS BIGGEST"], "JUPITER IS THE BIGGEST PLANET."),
 (["WHAT IS THE BIGGEST ANIMAL", "WHICH ANIMAL IS BIGGEST"], "THE BLUE WHALE IS THE BIGGEST ANIMAL."),
 (["WHAT IS THE FASTEST ANIMAL", "WHICH ANIMAL IS FASTEST"], "THE CHEETAH IS THE FASTEST LAND ANIMAL."),
 (["WHAT IS THE TALLEST MOUNTAIN", "WHAT IS THE HIGHEST MOUNTAIN", "WHAT IS MOUNT EVEREST"], "MOUNT EVEREST IS THE HIGHEST MOUNTAIN."),
 (["WHAT IS THE BIGGEST OCEAN", "WHAT IS THE PACIFIC"], "THE PACIFIC IS THE BIGGEST OCEAN."),
 (["WHAT DO COWS EAT", "WHAT DOES A COW EAT"], "COWS EAT GRASS."), (["WHAT DO CATS EAT", "WHAT DOES A CAT EAT"], "CATS EAT MEAT AND FISH."),
 (["WHAT DO BEES MAKE", "WHO MAKES HONEY"], "BEES MAKE HONEY."), (["WHERE DOES MILK COME FROM", "WHO MAKES MILK"], "MILK COMES FROM COWS."),
 (["WHAT COLOR IS GRASS", "WHY IS GRASS GREEN"], "GRASS IS GREEN."), (["WHAT COLOR IS SNOW"], "SNOW IS WHITE."), (["WHAT COLOR IS A BANANA"], "A BANANA IS YELLOW."),
 (["WHAT DO RED AND BLUE MAKE", "MIX RED AND BLUE"], "RED AND BLUE MAKE PURPLE."), (["WHAT DO BLUE AND YELLOW MAKE", "MIX BLUE AND YELLOW"], "BLUE AND YELLOW MAKE GREEN."),
 (["WHAT DO RED AND YELLOW MAKE", "MIX RED AND YELLOW"], "RED AND YELLOW MAKE ORANGE."),
 (["WHEN DOES WATER BOIL", "HOW HOT IS BOILING WATER"], "WATER BOILS AT 212 F OR 100 C."), (["WHEN DOES WATER FREEZE", "HOW COLD IS ICE"], "WATER FREEZES AT 32 F OR 0 C."),
 (["COUNT TO TEN", "COUNT TO 10", "CAN YOU COUNT"], "1 2 3 4 5 6 7 8 9 10!"), (["SAY THE ALPHABET", "DO YOU KNOW THE ALPHABET"], "A B C D E F G. THAT IS ENOUGH!"),
 (["DO YOU REMEMBER THINGS", "CAN YOU REMEMBER", "DO YOU HAVE A MEMORY", "WILL YOU REMEMBER ME"], "I REMEMBER THIS CHAT UNTIL IT GETS TOO LONG."),
 (["WHO MADE THE COCO NANO", "WHAT CAN THE COCO NANO DO"], "THE NANO IS A COCO 2 AND A COCO 3 ON AN FPGA."),
]
PETS = "DOG CAT BIRD FISH HORSE FROG MOUSE SNAKE".split()
PETNAMES = "REX SPOT MAX BELLA TIGER LUCKY FLUFFY SMOKEY ROCKY COCO BUDDY GINGER".split()
HOMES = [a for a, _ in CAPITAL]
KNOWN = {w for t in (CAPITAL, WHATIS) for p in t for w in p[0].split() + (p[1].split() if t is CAPITAL else [])}
KNOWN |= {w + "S" for w in KNOWN} | {"SHAKESPEARE", "KINGS", "QUEENS", "OCEAN", "RADIO", "WINDOWS"}
corpus.UNKNOWN[:] = [w for w in corpus.UNKNOWN if w not in KNOWN]
IDK = ["I DO NOT KNOW ABOUT THAT.", "I NEVER LEARNED THAT. ASK ME SOMETHING ELSE.", "THAT IS TOO HARD FOR ME."]


def newname(r):
    return r.choice(NAMES) if r.random() < .6 else noun(r)[:9]


def know(r):
    x = r.random()
    if x < .3:
        c, k = r.choice(CAPITAL)
        if r.random() < .75:
            return r.choice(["WHAT IS THE CAPITAL OF ", "CAPITAL OF ", "WHATS THE CAPITAL OF ", "NAME THE CAPITAL OF ", "WHAT CITY IS THE CAPITAL OF "]) + c, f"THE CAPITAL OF {c} IS {k}."
        return r.choice(["WHERE IS ", "WHAT COUNTRY IS {} IN", "WHAT IS "]).replace("{}", k) + ("" if False else ""), None, k, c
    if x < .4:
        a, s = r.choice(SOUND)
        return r.choice([f"WHAT DOES A {a} SAY", f"WHAT SOUND DOES A {a} MAKE", f"WHAT NOISE DOES A {a} MAKE"]), f"A {a} SAYS {s}."
    if x < .5:
        a, b = r.choice(OPP)
        if r.random() < .5: a, b = b, a
        return r.choice(["WHAT IS THE OPPOSITE OF ", "OPPOSITE OF ", "WHATS THE OPPOSITE OF "]) + a, f"THE OPPOSITE OF {a} IS {b}."
    if x < .8:
        k, d = r.choice(WHATIS)
        return r.choice(["WHAT IS ", "WHAT IS ", "TELL ME ABOUT ", "EXPLAIN ", "WHATS ", "WHAT DO YOU KNOW ABOUT ", "DESCRIBE "]) + k, d
    q, a = r.choice(EXACT)
    return r.choice(q), a


def ask_known(r):
    t = know(r)
    if len(t) == 4:                                            # a city: where is it?
        _, _, k, c = t
        return r.choice([f"WHERE IS {k}", f"WHAT IS {k}", f"TELL ME ABOUT {k}"]), f"{k} IS THE CAPITAL OF {c}."
    return t


def sums(r):
    k = r.random()
    if k < .5:
        a, b = r.randrange(13), r.randrange(13); o, w, c = "+", "PLUS", a + b
    elif k < .75:
        b, c = r.randrange(11), r.randrange(11); a = b + c; o, w = "-", "MINUS"
    else:
        a, b = r.randrange(11), r.randrange(11); o, w, c = "TIMES", "TIMES", a * b
    e = f"{a} {w} {b}" if o == "TIMES" or r.random() < .4 else r.choice([f"{a}{o}{b}", f"{a} {o} {b}"])
    return r.choice(["WHAT IS ", "", "HOW MUCH IS ", "WHATS "]) + e, f"{a} {o} {b} IS {c}."


def dialogue(r):
    n = r.choice([1, 2, 3, 4, 5, 6, 7]); out = []; me = {}; last = None
    while len(out) < n:
        x = r.random(); kind = None; raw = False
        if x < .30:                                            # about the user, then or now
            f = r.choice(["name", "name", "color", "like", "pet", "petname", "home", "age"])
            tell = f not in me or r.random() < .15
            if tell and r.random() < .22 and f not in me:       # asked, but never told
                q, a = {"name": (["WHAT IS MY NAME", "WHO AM I", "DO YOU KNOW MY NAME"], "YOU HAVE NOT TOLD ME YOUR NAME."),
                        "color": (["WHAT IS MY FAVORITE COLOR", "WHAT COLOR DO I LIKE"], "YOU HAVE NOT TOLD ME THAT."),
                        "like": (["WHAT DO I LIKE", "DO YOU KNOW WHAT I LIKE"], "YOU HAVE NOT TOLD ME THAT."),
                        "pet": (["WHAT PET DO I HAVE", "DO I HAVE A PET"], "YOU HAVE NOT TOLD ME THAT."),
                        "petname": (["WHAT IS MY PET CALLED", "WHAT IS THE NAME OF MY PET"], "YOU HAVE NOT TOLD ME THAT."),
                        "home": (["WHERE DO I LIVE", "WHERE IS MY HOME"], "YOU HAVE NOT TOLD ME THAT."),
                        "age": (["HOW OLD AM I", "WHAT IS MY AGE"], "YOU HAVE NOT TOLD ME THAT.")}[f]
                q = r.choice(q)
            elif tell:
                if f == "name":
                    v = newname(r); q = r.choice(["MY NAME IS ", "I AM ", "IM ", "CALL ME ", "HI I AM ", "HELLO MY NAME IS ", "THIS IS "]) + v
                    a = r.choice([f"HELLO {v}! HOW ARE YOU?", f"HI {v}! NICE TO MEET YOU."])
                elif f == "color":
                    v = r.choice(COLORS); q = r.choice(["MY FAVORITE COLOR IS ", "I LIKE THE COLOR ", "THE BEST COLOR IS "]) + v; a = f"{v} IS A NICE COLOR!"
                elif f == "like":
                    v = r.choice(corpus.LIKES); q = r.choice(["I LIKE ", "I LOVE ", "I ENJOY "]) + v; a = r.choice([f"I LIKE {v} TOO!", f"WHY DO YOU LIKE {v}?"])
                elif f == "pet":
                    v = r.choice(PETS); q = r.choice(["I HAVE A ", "MY PET IS A ", "I OWN A "]) + v; a = f"A {v} IS A GOOD PET. WHAT IS IT CALLED?"
                elif f == "petname":
                    v = r.choice(PETNAMES) if r.random() < .6 else noun(r)[:9]; p = r.choice(PETS + ["PET"])
                    q = r.choice([f"MY {p} IS CALLED {v}", f"MY {p} IS NAMED {v}", f"ITS NAME IS {v}", f"MY {p}S NAME IS {v}"]); a = f"{v} IS A GREAT NAME!"
                elif f == "home":
                    v = r.choice(HOMES); q = r.choice(["I LIVE IN ", "I AM FROM ", "MY HOME IS IN "]) + v; a = f"I WOULD LIKE TO SEE {v}."
                else:
                    v = str(r.randrange(5, 90)); q = r.choice([f"I AM {v} YEARS OLD", f"IM {v} YEARS OLD", f"MY AGE IS {v}"]); a = f"{v} IS A GOOD AGE."
                me[f] = v
            else:
                v = me[f]
                q, a = {"name": (["WHAT IS MY NAME", "WHO AM I", "DO YOU KNOW MY NAME", "SAY MY NAME", "DO YOU REMEMBER MY NAME"], f"YOUR NAME IS {v}."),
                        "color": (["WHAT IS MY FAVORITE COLOR", "WHAT COLOR DO I LIKE"], f"YOU LIKE {v}."),
                        "like": (["WHAT DO I LIKE", "DO YOU KNOW WHAT I LIKE"], f"YOU LIKE {v}."),
                        "pet": (["WHAT PET DO I HAVE", "DO I HAVE A PET"], f"YOU HAVE A {v}."),
                        "petname": (["WHAT IS MY PET CALLED", "WHAT IS THE NAME OF MY PET"], f"YOUR PET IS CALLED {v}."),
                        "home": (["WHERE DO I LIVE", "WHERE IS MY HOME"], f"YOU LIVE IN {v}."),
                        "age": (["HOW OLD AM I", "WHAT IS MY AGE"], f"YOU ARE {v}.")}[f]
                q = r.choice(q)
        elif x < .54: q, a = ask_known(r)
        elif x < .63: q, a = sums(r); raw = True
        elif x < .67 and last in ("joke", "story"):             # "another one"
            q = r.choice(["ANOTHER", "ANOTHER ONE", "ONE MORE", "AGAIN", "MORE", "TELL ME ANOTHER ONE", "ANOTHER ONE PLEASE"]); kind = last
            a = r.choice(JOKES) if last == "joke" else corpus.story(r)[1]
        elif x < .75:
            h = r.choice(corpus.ANIMALS) if r.random() < .6 else None; q, a = corpus.story(r, h); kind = "story"
            if q.startswith("TELL ME ABOUT"): q = "TELL ME A STORY ABOUT " + corpus._an(h)
        elif x < .81:
            u = noun(r); q, a = r.choice(corpus.UNKQ).format(u if r.random() < .8 else u + " " + noun(r)), r.choice(IDK)
            if "CAPITAL" in q: a = "I DO NOT KNOW THAT CAPITAL."
        elif x < .85:
            t = r.choice(corpus.LIKES) if r.random() < .6 else noun(r)
            q = r.choice(["DO YOU LIKE ", "WHAT DO YOU THINK OF ", "DO YOU ENJOY "]) + t
            a = f"YES, I LIKE {t}. DO YOU?" if t in corpus.LIKES else "I HAVE NEVER TRIED THAT. DO YOU LIKE IT?"
        else:
            qs, ans = r.choice(QA); q, a = r.choice(qs), r.choice(ans); kind = "joke" if ans is JOKES else None
        if not raw and r.random() < .35 and f"{q[-3:]}" and not (x < .30 and tell_like(q)): q = loosen(r, q)
        if not raw and r.random() < .06 and len(q) > 6 and x >= .3:
            i = r.randrange(1, len(q) - 1); q = r.choice([q[:i] + q[i + 1:], q[:i] + q[i] + q[i:], q[:i] + q[i + 1] + q[i] + q[i + 2:]])
        out.append((norm(q)[:60].strip(), a)); last = kind
    return out


JOKES = next(a for q, a in QA if "TELL ME A JOKE" in q)
JOKES += ["WHY DID THE BYTE CROSS THE ROAD? IT WAS A LITTLE BIT LOST.", "WHAT DO YOU CALL A SLEEPY BULL? A BULLDOZER.",
          "WHY IS SIX AFRAID OF SEVEN? BECAUSE SEVEN ATE NINE.", "WHAT HAS KEYS BUT NO DOORS? A PIANO.",
          "HOW DO TREES GO ONLINE? THEY LOG IN.", "WHY DID THE COW CROSS THE ROAD? TO GET TO THE MOOVIES."]


def tell_like(q):                       # never add words around something to be remembered
    return q.split()[0] in ("MY", "I", "IM", "CALL", "HI", "HELLO", "THIS", "ITS", "THE")


if __name__ == "__main__":
    import random
    r = random.Random(4)
    for _ in range(9):
        print("--"); [print("  ", q, "|", a) for q, a in dialogue(r)]
