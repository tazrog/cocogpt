"""export.py -- the trained brain and the programs as the files the CoCo loads (build/BRAIN.GPT,
build/PROGRAMS.DAT) and the tables of writer.asm (build/writer.asm)."""
import os, sys, importlib.util
import numpy as np
from learn import *
import export as X      # train/export.py: learn.py puts train/ first
TBASE, EMBED, POS, WEIGHTS, END = 0x4E00, 0x5600, 0x7800, 0x8000, 0xE480
B = os.path.join(ROOT, "build"); KBASE = 256 - len(SPECIAL)
SAY = dict(HELLO="HELLO! WHAT PROGRAM SHALL I\rWRITE FOR YOU?", HELP="", NO="I CAN NOT WRITE THAT ONE.\rTYPE HELP TO SEE WHAT I CAN DO.", THANKS="YOU ARE WELCOME!",
           BYE="GOODBYE! PRESS BREAK FOR BASIC.", WHO="I AM COCOGPT, A TINY AI IN 64K.\rI WRITE BASIC PROGRAMS.")

def brain():
    d = X.ints(BRAIN); p = T2().p[3:]; assert len(p) == 253 and p[KBASE - 3:] == SPECIAL
    head = b"CW" + b"".join(bytes([len(s)]) + s.encode() for s in p[:KBASE - 3]) + b"\0"; assert len(head) <= EMBED - TBASE
    w = b"".join(X.rows(*l[n], 64 if n in "qk" else 32) for l in d["layers"] for n in ("q", "k", "v", "o", "f1", "f2"))
    e, pos = X.rows(d["e"], d["hb"], 0), d["p"].astype(np.int8).tobytes()
    assert len(e) == POS - EMBED and len(pos) == WEIGHTS - POS and len(w) == END - WEIGHTS
    return head.ljust(EMBED - TBASE, b"\0") + e + pos + w

def programs():
    """the file, and (sector, offset, sectors, numbers) of each"""
    out = b""; tab = []; w = lambda v: v.to_bytes(2, "big")
    for i, k in enumerate(KINDS + [Kind("HELP", "", [], [], [], [], open(os.path.join(HERE, "help.txt")).read().rstrip().split("\n"))]):
        body = "\r".join(k.body) + "\r"
        for n in "123": body = body.replace("{%s}" % n, chr(int(n)))
        body = body.replace("{A}", "\4")
        r = bytes([i]) + k.name.encode() + b"\0" + k.title.encode() + b"\0" + bytes([len(k.args)]) + b"".join(bytes([a.color]) + w(a.default) + w(a.lo) + w(a.hi) for a in k.args) + ("".join(k.texts) + "\0" + body + "\0").encode()
        s, o = divmod(len(out), 256); n = (o + len(r) + 255) // 256; assert s < 256 and n * 256 <= 0xB00, k.name
        tab.append((s, o, n, len(k.args))); out += r
    return out, tab

if __name__ == "__main__":
    os.makedirs(B, exist_ok=True); open(B + "/exp.bin", "wb").write(bytes(int(255 * np.exp(-i / 8) + .5) for i in range(64)))
    open(B + "/BRAIN.GPT", "wb").write(brain()); d, tab = programs(); open(B + "/PROGRAMS.DAT", "wb").write(d)
    with open(B + "/writer.asm", "w") as f:
        f.write(f"* made by writer/export.py\nKBASE   equ  {KBASE}\nNKIND   equ  {len(KINDS)}\nNREPLY  equ  {len(REPLIES)}\nktab    equ  *\n")
        for t in tab: f.write("        fcb  %d,%d,%d,%d\n" % t)
        f.write("ntab    equ  *\n" + "".join(f'        fdb  {v}\n        fcc  "{n}"\n        fcb  0\n' for n, v in WORDS.items()) + "        fdb  0\n")
        f.write("rtab    fdb  " + ",".join("r" + r.lower() for r in REPLIES) + "\n")
        for r in REPLIES: f.write(f"r{r.lower():7s}equ  *\n" + "".join(f'        fcc  "{l}"\n        fcb  13\n' for l in SAY[r].split("\r") if l) + "        fcb  0\n")
    print("PROGRAMS.DAT", len(d))
