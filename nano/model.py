"""model.py -- the CoCo Nano's GPT, with the 6809's arithmetic (see ../train/model.py).

40 dimensions, 5 heads, 2 layers, 176 pieces of context, 512 pieces. Each
layer's feed-forward part is one of 6 experts, chosen by the piece being read:
six times the knowledge for the same number of multiplications.
"""
import torch, torch.nn as nn, torch.nn.functional as F, tok
D, H, L, T, FF, V, NEXP = 40, 5, 2, 176, 80, tok.NV, tok.NEXP

def ste(hard, soft): return soft + (hard - soft).detach()
def rnd(x): return ste(torch.floor(x + .5), x)
def sat(x, lo=-128, hi=127):
    c = x.clamp(lo, hi); return c + .02 * (x - c) - (.02 * (x - c)).detach()
def over(a, pen): m = a.abs(); pen.append(F.relu(m / 23000 - 1).square().mean() * 50 + F.relu(m.amax() / 27000 - 1))
class Lin(nn.Module):
    def __init__(s, n, m, std): super().__init__(); s.w = nn.Parameter(torch.randn(m, n) * std); s.b = nn.Parameter(torch.zeros(m))
    def ints(s): return rnd(s.w.clamp(-127/64, 127/64) * 64), rnd(s.b * 2048)
    def forward(s, x, pen): a = F.linear(x, *s.ints()); over(a, pen); return a

class Block(nn.Module):
    def __init__(s):
        super().__init__(); s.q, s.k, s.v, s.o = Lin(D, D, .18), Lin(D, D, .18), Lin(D, D, .18), Lin(D, D, .07)
        s.f1 = nn.ModuleList(Lin(D, FF, .18) for _ in range(NEXP)); s.f2 = nn.ModuleList(Lin(FF, D, .05) for _ in range(NEXP))
        i = torch.arange(64); s.register_buffer("tab", torch.floor(255 * torch.exp(-i / 8) + .5), persistent=False)
    def forward(s, x, ex, pen):
        B, N, _ = x.shape; sp = lambda y: y.view(B, N, H, 8).transpose(1, 2)
        q = sp(sat(rnd(s.q(x, pen) / 128), -64, 63)); k = sp(sat(rnd(s.k(x, pen) / 128), -64, 63)); v = sp(sat(rnd(s.v(x, pen) / 64)))
        sc = (q @ k.transpose(2, 3)).masked_fill(torch.ones(N, N, dtype=torch.bool).triu(1), -1e6); soft = F.softmax(sc / 256, -1)
        with torch.no_grad():
            i = ((sc.amax(-1, keepdim=True) - sc) / 32).long(); w = s.tab[i.clamp(max=63)] * (i < 64)
            R = torch.floor((2**24 - 1) / w.sum(-1, keepdim=True)).clamp(max=65535); hard = torch.floor(w * R / 65536)   # exact: under 2^24
        y = sat(rnd((ste(hard, soft * 256) @ v) / 256)).transpose(1, 2).reshape(B, N, D); x = sat(x + sat(rnd(s.o(y, pen) / 64)))
        fx = x.reshape(-1, D); parts = []; order = []
        for e in range(NEXP):
            ix = (ex == e).nonzero()[:, 0]
            if len(ix): h = F.relu(sat(rnd(s.f1[e](fx[ix], pen) / 64))); parts.append(sat(rnd(s.f2[e](h, pen) / 64))); order.append(ix)
        inv = torch.empty(len(ex), dtype=torch.long); o = torch.cat(order); inv[o] = torch.arange(len(ex))
        return sat(x + torch.cat(parts)[inv].view(B, N, D))

class GPT(nn.Module):
    def __init__(s):
        super().__init__(); s.e = nn.Parameter(torch.randn(V, D) * .5); s.p = nn.Parameter(torch.randn(T, D) * .15); s.hb = nn.Parameter(torch.zeros(V))
        s.b = nn.ModuleList(Block() for _ in range(L)); s.register_buffer("ex", torch.tensor(tok.Tok().expert), persistent=False)
    def emb(s): return rnd((s.e * 32).clamp(-127, 127)), rnd((s.p * 32).clamp(-127, 127))
    def forward(s, t, mask):
        pen = []; e, p = s.emb(); x = sat(F.embedding(t, e) + p[:t.shape[1]]); ex = s.ex[t].reshape(-1)
        for b in s.b: x = b(x, ex, pen)
        a = F.linear(x[mask], e, rnd(s.hb * 1024)); over(a, pen); return a / 1024, sum(pen)
