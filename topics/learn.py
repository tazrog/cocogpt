"""learn.py NAME [steps [peak-lr [again]]] -- train one topic's brain into brains/NAME.pt.

Builds the topic's word pieces and 240,000 lessons, and has fast.c do the training (on one thread:
run several topics at once). With `again`, carries on from the brain and word pieces it has.
learn.py check -- fast.c's loss and gradient against torch's, for train/model.py's network.
"""
import os, random, subprocess, sys, tempfile
import numpy as np, torch, torch.nn.functional as F
from topics import *
import model, tok
from lessons import Lessons
BIN = os.path.join(ROOT, "build", "fast")

def build():
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(HERE + "/fast.c"):
        subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-o", BIN + str(os.getpid()), HERE + "/fast.c", "-lm"], check=True); os.replace(BIN + str(os.getpid()), BIN)

def data(L, n, seed):
    r = random.Random(seed); tk = tok.Tok(); X = np.zeros((n, 67), np.uint8); i = drop = 0
    while i < n:
        q, a = L.sample(r); q, a = tk.enc(q)[:33], tk.enc(a); s = [1] + q + [2] + a + [0]
        if len(s) > 65: drop += 1; continue
        X[i, 0] = len(q) + 1; X[i, 1] = len(s); X[i, 2:2 + len(s)] = s; i += 1
    return X, drop

def order(m):
    """the parameters as fast.c has them"""
    return [m.e, m.p, m.hb] + [p for b in m.b for n in ("q", "k", "v", "o", "f1", "f2") for p in (getattr(b, n).w, getattr(b, n).b)]
def save(m, f): np.concatenate([p.detach().numpy().ravel() for p in order(m)]).astype(np.float32).tofile(f)
def load(m, f):
    a = np.fromfile(f, np.float32); i = 0
    for p in order(m): p.data = torch.from_numpy(a[i:i + p.numel()].reshape(p.shape).copy()); i += p.numel()

def check(d):
    use("GENERAL"); import corpus; r = random.Random(3); tk = tok.Tok(); X = np.zeros((128, 67), np.uint8); i = 0
    while i < 128:
        q, a = corpus.sample(r); q, a = tk.enc(q), tk.enc(a); s = [1] + q + [2] + a + [0]
        if len(s) <= 65: X[i, 0] = len(q) + 1; X[i, 1] = len(s); X[i, 2:2 + len(s)] = s; i += 1
    X.tofile(d + "/x")
    for what in ("new", "trained"):
        torch.manual_seed(4); m = model.GPT()
        if what == "trained": m.load_state_dict(torch.load(os.path.join(ROOT, "train", "brain.pt")))
        save(m, d + "/p"); out = subprocess.run([BIN, d + "/p", d + "/x", "grad", d + "/g"], check=True, capture_output=True, text=True).stdout
        n = X[:, 1].max(); x = torch.from_numpy(X[:, 2:2 + n].astype(np.int64)); pos = torch.arange(n - 1); k = torch.from_numpy(X[:, :2].astype(np.int64))
        mask = (pos >= k[:, :1]) & (pos < k[:, 1:] - 1); lg, pen = m(x[:, :-1], mask); loss = F.cross_entropy(lg, x[:, 1:][mask]); loss.backward()
        g = np.concatenate([p.grad.numpy().ravel() for p in order(m)]); h = np.fromfile(d + "/g", np.float32); cos = g @ h / np.linalg.norm(g) / np.linalg.norm(h)
        print(f"{what}: loss torch {loss.item():.6f} fast {out.split()[0]}   gradient cosine {cos:.6f}, size ratio {np.linalg.norm(h)/np.linalg.norm(g):.6f}, penalty {pen.item():.5f} / {out.split()[1]}")

if __name__ == "__main__":
    torch.set_num_threads(1); name = sys.argv[1]; build()
    with tempfile.TemporaryDirectory() as d:
        if name == "check": check(d); sys.exit()
        steps = sys.argv[2] if len(sys.argv) > 2 else "12000"; peak = sys.argv[3] if len(sys.argv) > 3 else "5e-3"; again = len(sys.argv) > 4
        os.makedirs(BRAINS, exist_ok=True); out = use(name); L = Lessons(name); torch.manual_seed(1); m = model.GPT()
        if again: m.load_state_dict(torch.load(out))
        else:
            class C: sample = staticmethod(L.sample)
            sys.modules["corpus"] = C; tok.build(n=30000)
        X, drop = data(L, 240000, 100 + again); X.tofile(d + "/x"); save(m, d + "/p"); print(name, "too long:", drop, "mean length", X[:, 1].mean(), flush=True)
        subprocess.run([BIN, d + "/p", d + "/x", steps, peak, str(int(again))], check=True); load(m, d + "/p"); torch.save(m.state_dict(), out)
