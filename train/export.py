"""export.py [model.pt] -- the trained model as the bytes the CoCo loads."""
import os, sys, numpy as np, torch
from model import *; import tok
HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "..", "build")

def ints(path):
    m = GPT(); m.load_state_dict(torch.load(path)); I = lambda t: t.detach().numpy().astype(np.int64)
    e, p = m.emb(); o = dict(e=I(e), p=I(p), hb=I(rnd(m.hb * 1024)), layers=[])
    for b in m.b: o["layers"].append({n: tuple(I(t) for t in getattr(b, n).ints()) for n in ("q", "k", "v", "o", "f1", "f2")})
    return o

def rows(w, b, rnd_):
    """bias (with rounding and the offset terms folded in), then weights + 128"""
    u = w + 128; out = bytearray()
    for r, bias in zip(u, b):
        c = int(bias) + rnd_ - 128 * int(r.sum()) + 16384 * len(r)
        out += (c & 0xffff).to_bytes(2, "big") + bytes(r.astype(np.uint8))
    return bytes(out)

if __name__ == "__main__":
    d = ints(sys.argv[1] if len(sys.argv) > 1 else os.path.join(B, "model.pt"))
    wr = lambda n, s: open(os.path.join(B, n), "wb").write(s)
    w = b"".join(rows(*l[n], 64 if n in "qk" else 32) for l in d["layers"] for n in ("q", "k", "v", "o", "f1", "f2"))
    wr("weights.bin", w); wr("weights1.bin", w[:13312]); wr("weights2.bin", w[13312:])
    wr("embed.bin", rows(d["e"], d["hb"], 0)); wr("pos.bin", d["p"].astype(np.int8).tobytes())
    wr("exp.bin", bytes(int(255 * np.exp(-i / 8) + .5) for i in range(64)))
    wr("pieces.bin", b"".join(bytes([len(s)]) + s.encode() for s in tok.Tok().p[3:]) + b"\0")
    for n in ("weights", "embed", "pos", "pieces"): print(n, os.path.getsize(os.path.join(B, n + ".bin")), end="  ")
    print()
