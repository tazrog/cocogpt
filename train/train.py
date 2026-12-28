"""train.py [minutes [peak-lr [name [start]]]] -- train, saving build/NAME.pt as it
goes; from build/START.pt if given."""
import sys, time, random, os, math, multiprocessing as mp, numpy as np, torch, torch.nn.functional as F
import corpus, tok
from model import *
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "build", (sys.argv[3] if len(sys.argv) > 3 else "model") + ".pt")

def make(seed, n=60000):
    r = random.Random(seed); tk = tok.Tok(); X = np.zeros((n, T + 1), np.uint8); N = np.zeros((n, 2), np.int64); i = 0; drop = 0
    while i < n:
        q, a = corpus.sample(r); q, a = tk.enc(q), tk.enc(a); s = [1] + q + [2] + a + [0]
        if len(s) > T + 1: drop += 1; continue
        X[i, :len(s)] = s; N[i] = len(q) + 1, len(s); i += 1
    return X, N, drop

if __name__ == "__main__":
    mins = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    torch.manual_seed(1); torch.set_num_threads(2); torch.set_flush_denormal(True)
    with mp.Pool(3) as pool: ds = pool.map(make, range(100, 112))
    X = np.concatenate([d[0] for d in ds]); N = np.concatenate([d[1] for d in ds])
    print("data", X.shape, "dropped", sum(d[2] for d in ds), "mean len", N[:, 1].mean(), flush=True)
    m = GPT()
    if len(sys.argv) > 4: m.load_state_dict(torch.load(os.path.join(HERE, '..', 'build', sys.argv[4] + '.pt')))
    print("params", sum(p.numel() for p in m.parameters()))
    opt = torch.optim.AdamW(m.parameters(), lr=3e-3, betas=(.9, .98), weight_decay=0.)
    B = 128; t0 = time.time(); step = 0; ema = None; rs = np.random.RandomState(0); peak = float(sys.argv[2]) if len(sys.argv) > 2 else 3e-3
    while (el := (time.time() - t0) / 60 / mins) < 1:
        lr = peak * min(1, (step + 1) / 300) * (.02 + .98 * .5 * (1 + math.cos(math.pi * el)))
        for g in opt.param_groups: g["lr"] = lr
        # batches of similar length waste less padding
        c = rs.randint(0, len(X), B * 8); c = c[np.argsort(N[c, 1])]
        for j in rs.permutation(8):
            ix = c[j * B:(j + 1) * B]; n = N[ix, 1].max()
            x = torch.from_numpy(X[ix, :n].astype(np.int64)); pos = torch.arange(n - 1)
            nn_ = torch.from_numpy(N[ix]); mask = (pos >= nn_[:, :1]) & (pos < nn_[:, 1:] - 1)
            lg, pen = m(x[:, :-1], mask); loss = F.cross_entropy(lg, x[:, 1:][mask])
            opt.zero_grad(); (loss + pen).backward(); torch.nn.utils.clip_grad_norm_(m.parameters(), 1.); opt.step(); step += 1
            ema = loss.item() if ema is None else .99 * ema + .01 * loss.item()
            if step % 200 == 0: print(f"{step} {(time.time()-t0)/60:.1f}m loss {ema:.4f} pen {pen.item():.4f}", flush=True)
            if step % 1000 == 0: torch.save(m.state_dict(), OUT)
    torch.save(m.state_dict(), OUT); print("done", step, ema)
