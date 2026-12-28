"""export.py -- each topic's brain as the file the CoCo loads (build/topics/NAME.GPT), and the
menu's table (build/topics.asm). The layout is in menu.asm."""
import os, sys
from topics import *
import numpy as np, tok, importlib.util
_s = importlib.util.spec_from_file_location("brain_export", os.path.join(ROOT, "train", "export.py")); X = importlib.util.module_from_spec(_s); _s.loader.exec_module(X)
TBASE, EMBED, POS, WEIGHTS, END = 0x4E00, 0x5600, 0x7800, 0x8000, 0xE480

def image(t):
    path = use(t.name); d = X.ints(path); p = tok.Tok().p[3:]
    text = f"COCOGPT  {t.title}\rTRY:\r" + "\r".join(t.ask) + "\r"
    head = b"CG" + text.encode() + b"\0" + b"".join(bytes([len(s)]) + s.encode() for s in p) + b"\0"
    room = EMBED - TBASE
    assert len(p) == 253 and len(head) <= room, (t.name, len(head))
    w = b"".join(X.rows(*l[n], 64 if n in "qk" else 32) for l in d["layers"] for n in ("q", "k", "v", "o", "f1", "f2"))
    e, pos = X.rows(d["e"], d["hb"], 0), d["p"].astype(np.int8).tobytes()
    assert len(e) == POS - EMBED and len(pos) == WEIGHTS - POS and len(w) == END - WEIGHTS
    return head.ljust(room, b"\0") + e + pos + w, len(head)

if __name__ == "__main__":
    B = os.path.join(ROOT, "build"); os.makedirs(B + "/topics", exist_ok=True)
    open(B + "/exp.bin", "wb").write(bytes(int(255 * np.exp(-i / 8) + .5) for i in range(64)))
    with open(B + "/topics.asm", "w") as f:
        f.write("* made by topics/export.py\nNTOPIC  equ  %d\nttab    equ  *\n" % len(TOPICS))
        for t in TOPICS:
            assert len(t.name) <= 8 and len(t.title) <= 14 and all(len(a) <= 31 for a in t.ask), t
            f.write(f'        fcb  {t.disk}\n        fcc  "{t.name:8s}"\n        fcc  "{t.title}"\n        fcb  ' + ",".join("0" * (15 - len(t.title))) + "\n")
        f.write("tend    equ  *\n")
    for t in TOPICS:
        if len(sys.argv) > 1 and t.name not in sys.argv[1:]: continue
        b, n = image(t); open(f"{B}/topics/{t.name}.GPT", "wb").write(b); print(f"{t.name} {len(b)} (text and pieces {n})")
