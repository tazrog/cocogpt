"""export.py [model.pt] -- the brain as one block of extended memory (../build/nano.bin), and tables for the program."""
import os, sys, numpy as np, torch
from model import *; import tok
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build")
PARTS = ("q", "k", "v", "o")
def ints(path):
    m = GPT(); m.load_state_dict(torch.load(path)); I = lambda t: t.detach().numpy().astype(np.int64); L2 = lambda l: tuple(I(t) for t in l.ints())
    e, p = m.emb(); return dict(e=I(e), p=I(p), hb=I(rnd(m.hb * 1024)), layers=[dict({n: L2(getattr(b, n)) for n in PARTS}, f1=[L2(l) for l in b.f1], f2=[L2(l) for l in b.f2]) for b in m.b])
def rows(w, b, r):                         # bias with rounding and the offset terms, then weights + 128
    u = w + 128; c = b + r - 128 * u.sum(1) + 16384 * u.shape[1]
    return b"".join((int(k) & 0xffff).to_bytes(2, "big") + x.astype(np.uint8).tobytes() for k, x in zip(c, u))
if __name__ == "__main__":
    d = ints(sys.argv[1] if len(sys.argv) > 1 else B + "/nano_model.pt"); wr = lambda n, s: open(f"{B}/{n}", "wb").write(s); t = tok.Tok()
    out = rows(d["e"], d["hb"], 0) + d["p"].astype(np.int8).tobytes(); tab = b""
    for l in d["layers"]:
        tab += len(out).to_bytes(3, "big"); out += b"".join(rows(*l[n], 64 if n in "qk" else 32) for n in PARTS)
        for e in range(NEXP): tab += len(out).to_bytes(3, "big"); out += rows(*l["f1"][e], 32) + rows(*l["f2"][e], 32)
    wr("nano.bin", out); wr("nano_tab.bin", tab); wr("exp.bin", bytes(int(255 * np.exp(-i / 8) + .5) for i in range(64)))
    wr("nano_pieces.bin", b"".join(bytes([len(s)]) + s.encode() for s in t.p[3:]) + b"\0"); wr("nano_expert.bin", bytes(3 * (1 + e) for e in t.expert))
    C = 11400; n = 0
    for f in os.listdir(B):
        if f.startswith("nano_part"): os.remove(f"{B}/{f}")
    for i in range(0, len(out), C): wr(f"nano_part{n:02d}.bin", out[i:i+C]); n += 1
    print(len(out), "bytes of brain in", n, "parts")
