"""topics.py -- the fifteen topics, and which disk each is on. The order is the menu's order.

Four brains fill a disk; disk 0 also holds the program, so it has room for three.
name: the CoCo's file name.  title: the menu's, 14 letters at most.  ask: shown when it has loaded.
"""
import collections, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "train"))
T = collections.namedtuple("T", "name disk title ask")
TOPICS = [
    T("GENERAL",  0, "GENERAL",        ["TELL ME A STORY", "WHAT IS 4+5", "TELL ME A JOKE"]),
    T("COCO",     0, "COLOR COMPUTER", ["WHAT IS THE GIME", "WHAT DOES PMODE DO", "HOW DO I DRAW A CIRCLE"]),
    T("SCIENCE",  0, "SCIENCE",        ["WHAT IS AN ATOM", "WHY IS THE SKY BLUE", "WHO WAS MARIE CURIE"]),
    T("USHIST",   1, "US HISTORY",     ["WHO WAS PAUL REVERE", "WHAT IS THE ALAMO", "WHEN WAS THE CIVIL WAR"]),
    T("WLDHIST",  1, "WORLD HISTORY",  ["WHO WAS CLEOPATRA", "WHAT HAPPENED IN 1066", "TELL ME ABOUT THE VIKINGS"]),
    T("LIT",      1, "LITERATURE",     ["WHO WROTE HAMLET", "WHAT IS MOBY DICK", "WHO WAS MARK TWAIN"]),
    T("GEO",      1, "GEOGRAPHY",      ["WHERE IS PARIS", "WHAT IS THE CAPITAL OF PERU", "WHAT IS THE EQUATOR"]),
    T("SPACE",    2, "SPACE",          ["WHY IS MARS RED", "WHAT IS A BLACK HOLE", "WHO WAS YURI GAGARIN"]),
    T("ANIMALS",  2, "ANIMALS",        ["WHAT IS THE FASTEST ANIMAL", "TELL ME ABOUT OWLS", "WHAT DO PANDAS EAT"]),
    T("BODY",     2, "HUMAN BODY",     ["HOW MANY BONES DO I HAVE", "WHY DO WE SLEEP", "WHAT DOES THE LIVER DO"]),
    T("INVENT",   2, "INVENTIONS",     ["WHO INVENTED THE RADIO", "WHAT WAS ENIAC", "WHO WAS HENRY FORD"]),
    T("MUSIC",    3, "MUSIC",          ["WHO WAS MOZART", "WHAT IS A CHORD", "WHERE DID JAZZ START"]),
    T("ART",      3, "ART",            ["WHO PAINTED THE MONA LISA", "WHAT IS CUBISM", "HOW DO I MAKE GREEN"]),
    T("MYTH",     3, "MYTHS",          ["WHO WAS ZEUS", "WHAT IS A CYCLOPS", "TELL ME ABOUT KING ARTHUR"]),
    T("SPORTS",   3, "SPORTS",         ["WHO WAS BABE RUTH", "HOW LONG IS A MARATHON", "WHAT IS A HAT TRICK"]),
]
BY = {t.name: t for t in TOPICS}
BRAINS = os.path.join(HERE, "brains")
def use(name):
    """point train/tok.py at this topic's word pieces; returns its trained brain's path"""
    import tok
    tok.VOCAB = os.path.join(BRAINS, name + ".json") if name != "GENERAL" else os.path.join(ROOT, "train", "vocab.json")
    return os.path.join(BRAINS, name + ".pt") if name != "GENERAL" else os.path.join(ROOT, "train", "brain.pt")
