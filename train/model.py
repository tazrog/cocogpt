"""model.py -- the GPT, with the 6809's arithmetic in the forward pass.

Activations are int8 at 1/32 (queries and keys 7-bit at 1/16), weights int8 at
1/64, accumulators int16 at 1/2048, logits int16 at 1/1024. No layer norm: the
residual stream simply saturates, as 8-bit adds on the CoCo do. Everything is
kept in integer units here; gradients pass straight through the rounding.
"""
import torch, torch.nn as nn, torch.nn.functional as F
D, H, L, T, FF, V = 32, 4, 2, 64, 128, 256

def ste(hard, soft): return soft + (hard - soft).detach()
def rnd(x): return ste(torch.floor(x + .5), x)
def sat(x, lo=-128, hi=127):
    c = x.clamp(lo, hi)
    return c + .02 * (x - c) - (.02 * (x - c)).detach()      # a little gradient past the rails

class Lin(nn.Module):
    def __init__(s, n, m, std):
        super().__init__(); s.w = nn.Parameter(torch.randn(m, n) * std); s.b = nn.Parameter(torch.zeros(m))
    def ints(s): return rnd(s.w.clamp(-127/64, 127/64) * 64), rnd(s.b * 2048)
    def forward(s, x, pen):
        w, b = s.ints(); a = F.linear(x, w, b)
        pen.append(F.relu(a.abs() / 24000 - 1).square().mean() * 50 + F.relu(a.abs().amax() / 28000 - 1))
        return a

class Block(nn.Module):
    def __init__(s):
        super().__init__()
        s.q, s.k, s.v = Lin(D, D, .2), Lin(D, D, .2), Lin(D, D, .2)
        s.o, s.f1, s.f2 = Lin(D, D, .08), Lin(D, FF, .2), Lin(FF, D, .04)
    def forward(s, x, pen):
        B, N, _ = x.shape
        sp = lambda y: y.view(B, N, H, D // H).transpose(1, 2)
        q = sp(sat(rnd(s.q(x, pen) / 128), -64, 63)); k = sp(sat(rnd(s.k(x, pen) / 128), -64, 63))
        v = sp(sat(rnd(s.v(x, pen) / 64)))
        sc = q @ k.transpose(2, 3)
        sc = sc.masked_fill(torch.ones(N, N, dtype=torch.bool).triu(1), -1e6)
        soft = F.softmax(sc / 256, -1)
        with torch.no_grad():
            i = torch.floor((sc.amax(-1, keepdim=True) - sc) / 32)
            w = torch.floor(255 * torch.exp(-i / 8) + .5) * (i < 64)
            R = torch.floor((2**24 - 1) / w.sum(-1, keepdim=True)).clamp(max=65535)
            hard = torch.floor(w.double() * R / 65536).float()
        y = sat(rnd((ste(hard, soft * 256) @ v) / 256)).transpose(1, 2).reshape(B, N, D)
        x = sat(x + sat(rnd(s.o(y, pen) / 64)))
        h = F.relu(sat(rnd(s.f1(x, pen) / 64)))
        return sat(x + sat(rnd(s.f2(h, pen) / 64)))

class GPT(nn.Module):
    def __init__(s):
        super().__init__()
        s.e = nn.Parameter(torch.randn(V, D) * .5); s.p = nn.Parameter(torch.randn(T, D) * .2)
        s.hb = nn.Parameter(torch.zeros(V)); s.b = nn.ModuleList(Block() for _ in range(L))
    def emb(s): return rnd((s.e * 32).clamp(-127, 127)), rnd((s.p * 32).clamp(-127, 127))
    def forward(s, t, mask=None):
        pen = []; e, p = s.emb()
        x = sat(e[t] + p[:t.shape[1]])
        for b in s.b: x = b(x, pen)
        if mask is not None: x = x[mask]
        a = F.linear(x, e, rnd(s.hb * 1024))
        pen.append(F.relu(a.abs() / 24000 - 1).square().mean() * 50 + F.relu(a.abs().amax() / 28000 - 1))
        return a / 1024, sum(pen)
