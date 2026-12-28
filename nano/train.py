"""train.py MINUTES RATE NAME [START] -- train on whole conversations; saves ../build/nano_NAME.pt"""
import sys, time, random, os, math, multiprocessing as mp, numpy as np, torch, torch.nn.functional as F
import lessons, tok
from model import *
B_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build")
def make(seed, n=20000):
    r = random.Random(seed); tk = tok.Tok(); X = np.zeros((n, T + 1), np.int16); M = np.zeros((n, T + 1), bool); N = np.zeros(n, np.int64)
    for i in range(n):
        s = []; m = []
        for q, a in lessons.dialogue(r):
            q, a = tk.enc(q), tk.enc(a)
            if len(s) + len(q) + len(a) + 3 > T + 1: break
            s += [1] + q + [2] + a; m += [0] * (len(q) + 2) + [1] * len(a); m[-len(a) - len(q) - 2] = len(s) > len(q) + len(a) + 2
        s.append(1); m.append(1); X[i, :len(s)] = s; M[i, :len(m)] = m; N[i] = len(s)
    return X, M, N
if __name__ == "__main__":
    mins, peak, name = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]; out = f"{B_}/nano_{name}.pt"
    torch.manual_seed(1); torch.set_num_threads(3); torch.set_flush_denormal(True)
    with mp.Pool(3) as pool: ds = pool.map(make, range(500, 515) if mins > 3 else range(500, 503), chunksize=1)
    X, M, N = (np.concatenate([d[i] for d in ds]) for i in range(3)); m = GPT()
    if len(sys.argv) > 4: m.load_state_dict(torch.load(f"{B_}/nano_{sys.argv[4]}.pt"))
    print("data", X.shape, "mean len", N.mean(), "params", sum(p.numel() for p in m.parameters()), flush=True)
    opt = torch.optim.AdamW(m.parameters(), lr=peak, betas=(.9, .98), weight_decay=0., foreach=True); B = 48; t0 = time.time(); step = 0; ema = None; rs = np.random.RandomState(0)
    while (el := (time.time() - t0) / 60 / mins) < 1:
        c = rs.randint(0, len(X), B * 8); c = c[np.argsort(N[c])]
        for j in rs.permutation(8):
            lr = peak * min(1, (step + 1) / 300) * (.02 + .98 * .5 * (1 + math.cos(math.pi * min(1, el))))
            for g in opt.param_groups: g["lr"] = lr
            ix = c[j * B:(j + 1) * B]; n = N[ix].max(); x = torch.from_numpy(X[ix, :n].astype(np.int64)); mk = torch.from_numpy(M[ix, 1:n])
            lg, pen = m(x[:, :-1], mk); loss = F.cross_entropy(lg, x[:, 1:][mk])
            opt.zero_grad(); (loss + pen).backward(); torch.nn.utils.clip_grad_norm_(m.parameters(), 1.); opt.step(); step += 1
            ema = loss.item() if ema is None else .99 * ema + .01 * loss.item()
            if step % 200 == 0: print(f"{step} {(time.time()-t0)/60:.1f}m loss {ema:.4f} pen {pen.item():.4f}", flush=True)
            if step % 1000 == 0: torch.save(m.state_dict(), out)
    torch.save(m.state_dict(), out); print("done", step, ema)
