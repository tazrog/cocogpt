/* fast.c -- trains the network of train/model.py, about ten times as fast as torch does here.
 *
 *   fast PARAMS DATA STEPS PEAK-LR SEED        PARAMS is read, trained, and written back
 *   fast PARAMS DATA grad OUT                  loss and gradient of the first 128 lines (learn.py check)
 *
 * PARAMS: float32s, in the order of model.py's state_dict. DATA: lines of 67 bytes: question
 * length + 1, whole length, 65 pieces. The same integers forward and the same straight-through
 * gradients back; one sentence at a time, so there is no padding. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#define D 32
#define FF 128
#define V 256
#define TT 64
#define MAXM 128
#define BATCH 128
typedef float F;
#define AL __attribute__((aligned(64)))
/* where things are in PARAMS: e p hb, then for each layer q k v o f1 f2, each weights then biases */
enum { E0 = 0, P0 = V * D, H0 = P0 + TT * D, L0 = H0 + V, SQ = D * D + D, LS = 4 * SQ + (FF * D + FF) + (D * FF + D), NP = L0 + 2 * LS };
static F par[NP] AL, grd[NP] AL, m1[NP] AL, m2[NP] AL, qp[NP] AL, wt[NP] AL;   /* wt: weights turned round */
static F expt[64];
static const int offs[6] = { 0, SQ, 2 * SQ, 3 * SQ, 4 * SQ, 4 * SQ + FF * D + FF }, ni[6] = { D, D, D, D, D, FF }, no[6] = { D, D, D, D, FF, D };
static inline F r_(F x) { return floorf(x + .5f); }
static inline F cl(F x, F a, F b) { return x < a ? a : x > b ? b : x; }
static double pensum;

static void quant(void) {
	for (int i = 0; i < H0; i++) qp[i] = r_(cl(par[i] * 32, -127, 127));
	for (int i = H0; i < L0; i++) qp[i] = r_(par[i] * 1024);
	for (int l = 0; l < 2; l++) for (int k = 0; k < 6; k++) {
		int o = L0 + l * LS + offs[k], w = ni[k] * no[k];
		for (int i = 0; i < w; i++) qp[o + i] = r_(cl(par[o + i], -127.f / 64, 127.f / 64) * 64);
		for (int i = 0; i < no[k]; i++) qp[o + w + i] = r_(par[o + w + i] * 2048);
		for (int i = 0; i < no[k]; i++) for (int j = 0; j < ni[k]; j++) wt[o + j * no[k] + i] = qp[o + i * ni[k] + j];
	}
}
/* a = W x + b for n positions; W turned round */
#define MUL(NAME, NI, NO) static void NAME(int n, const F *restrict x, const F *restrict w, const F *restrict b, F *restrict a) { \
	for (int t = 0; t < n; t++) { F s[NO] AL; memcpy(s, b, sizeof s); \
		for (int j = 0; j < NI; j++) { F v = x[t * NI + j]; if (v != 0) for (int i = 0; i < NO; i++) s[i] += v * w[j * NO + i]; } \
		memcpy(a + t * NO, s, sizeof s); } }
MUL(mul3232, D, D) MUL(mul32128, D, FF) MUL(mul12832, FF, D)
/* the way back: ga -> gradient of W (as it is stored), b and x */
#define BAK(NAME, NI, NO) static void NAME(int n, const F *restrict x, const F *restrict w, const F *restrict ga, F *restrict gw, F *restrict gb, F *restrict gx) { \
	for (int t = 0; t < n; t++) { F s[NI] AL; memset(s, 0, sizeof s); const F *xt = x + t * NI; \
		for (int i = 0; i < NO; i++) { F g = ga[t * NO + i]; if (g == 0) continue; gb[i] += g; \
			for (int j = 0; j < NI; j++) { gw[i * NI + j] += g * xt[j]; s[j] += g * w[i * NI + j]; } } \
		for (int j = 0; j < NI; j++) gx[t * NI + j] += s[j]; } }
BAK(bak3232, D, D) BAK(bak32128, D, FF) BAK(bak12832, FF, D)

/* keep the sums inside 16 bits: adds to ga */
static void pen(int n, const F *a, F *ga, F mean) {
	F mx = 0; int at = 0; double s = 0;
	for (int i = 0; i < n; i++) { F b = fabsf(a[i]); if (b > mx) mx = b; }
	if (mx <= 24000) return;
	for (int i = 0; i < n; i++) { F b = fabsf(a[i]), r = b / 24000 - 1; if (b == mx) at = i;
		if (r > 0) { s += r * r; ga[i] += 100 * mean * r * (a[i] > 0 ? 1 : -1) / 24000; } }
	pensum += 50 * mean * s;
	if (mx > 28000) { pensum += (mx / 28000 - 1) / 8; ga[at] += (a[at] > 0 ? 1 : -1) / 28000.f / 8; }
}
#define SATG(x, lo, hi) ((x) < (lo) || (x) > (hi) ? .02f : 1.f)

struct lay { F x0[TT * D] AL, aq[TT * D] AL, ak[TT * D] AL, av[TT * D] AL, q[TT * D] AL, k[TT * D] AL, v[TT * D] AL, hard[4][TT][TT] AL, soft[4][TT][TT] AL,
	yr[TT * D] AL, y[TT * D] AL, ao[TT * D] AL, s1[TT * D] AL, x1[TT * D] AL, a1[TT * FF] AL, h[TT * FF] AL, a2[TT * D] AL, s2[TT * D] AL; };
static struct lay ly[2]; static F gx[TT * D] AL;

static void satadd(int n, const F *x, const F *a, F *s, F *out) {
	for (int i = 0; i < n * D; i++) { F c = cl(r_(a[i] / 64), -128, 127); s[i] = x[i] + c; out[i] = cl(s[i], -128, 127); }
}
static void fwd(int n, struct lay *L, const F *Q, const F *Wt, F *out) {
	const F *x = L->x0;
#define BI(k) (Q + offs[k] + ni[k] * no[k])
	mul3232(n, x, Wt + offs[0], BI(0), L->aq); mul3232(n, x, Wt + offs[1], BI(1), L->ak); mul3232(n, x, Wt + offs[2], BI(2), L->av);
	for (int i = 0; i < n * D; i++) { L->q[i] = cl(r_(L->aq[i] / 128), -64, 63); L->k[i] = cl(r_(L->ak[i] / 128), -64, 63); L->v[i] = cl(r_(L->av[i] / 64), -128, 127); }
	for (int h = 0; h < 4; h++) {
		F kt[8][TT] AL, vt[8][TT] AL;
		for (int t = 0; t < n; t++) for (int d = 0; d < 8; d++) { kt[d][t] = L->k[t * D + h * 8 + d]; vt[d][t] = L->v[t * D + h * 8 + d]; }
		for (int t = 0; t < n; t++) {
			F sc[TT] AL = {0}, w[TT] AL, *sf = L->soft[h][t], *hd = L->hard[h][t]; const F *q = L->q + t * D + h * 8;
			for (int d = 0; d < 8; d++) for (int j = 0; j <= t; j++) sc[j] += q[d] * kt[d][j];
			F mx = -1e9, s = 0; for (int j = 0; j <= t; j++) mx = sc[j] > mx ? sc[j] : mx;
			for (int j = 0; j <= t; j++) { sf[j] = expf((sc[j] - mx) / 256); s += sf[j]; }
			for (int j = 0; j <= t; j++) sf[j] /= s;
			int si = 0; for (int j = 0; j <= t; j++) { int i = (int)((mx - sc[j]) / 32); w[j] = i < 64 ? expt[i] : 0; si += (int)w[j]; }
			int R = ((1 << 24) - 1) / si; if (R > 65535) R = 65535;
			for (int j = 0; j <= t; j++) hd[j] = floorf(w[j] * (F)R / 65536);
			for (int d = 0; d < 8; d++) { F a = 0; for (int j = 0; j <= t; j++) a += hd[j] * vt[d][j]; L->yr[t * D + h * 8 + d] = r_(a / 256); }
		}
	}
	for (int i = 0; i < n * D; i++) L->y[i] = cl(L->yr[i], -128, 127);
	mul3232(n, L->y, Wt + offs[3], BI(3), L->ao); satadd(n, x, L->ao, L->s1, L->x1);
	mul32128(n, L->x1, Wt + offs[4], BI(4), L->a1);
	for (int i = 0; i < n * FF; i++) L->h[i] = cl(r_(L->a1[i] / 64), 0, 127);
	mul12832(n, L->h, Wt + offs[5], BI(5), L->a2); satadd(n, L->x1, L->a2, L->s2, out);
}
/* gx: gradient of this layer's output, becomes that of its input. pm: 1 / positions in the batch */
static void bwd(int n, struct lay *L, const F *Q, F *G, F pm) {
	static F ga[TT * FF] AL, g1[TT * D] AL, gh[TT * FF] AL, gy[TT * D] AL, gq[TT * D] AL, gk[TT * D] AL, gv[TT * D] AL;
#define GW(k) (G + offs[k])
#define GB(k) (G + offs[k] + ni[k] * no[k])
	for (int i = 0; i < n * D; i++) { F g = gx[i] * SATG(L->s2[i], -128, 127); g1[i] = g; F r = r_(L->a2[i] / 64); ga[i] = g * SATG(r, -128, 127) / 64; }
	pen(n * D, L->a2, ga, pm / D); memset(gh, 0, n * FF * sizeof(F));
	bak12832(n, L->h, Q + offs[5], ga, GW(5), GB(5), gh);
	for (int i = 0; i < n * FF; i++) { F r = r_(L->a1[i] / 64); ga[i] = r > 0 ? gh[i] * SATG(r, -128, 127) / 64 : 0; }
	pen(n * FF, L->a1, ga, pm / FF);
	bak32128(n, L->x1, Q + offs[4], ga, GW(4), GB(4), g1);
	for (int i = 0; i < n * D; i++) { F g = g1[i] * SATG(L->s1[i], -128, 127); gx[i] = g; F r = r_(L->ao[i] / 64); ga[i] = g * SATG(r, -128, 127) / 64; }
	pen(n * D, L->ao, ga, pm / D); memset(gy, 0, n * D * sizeof(F));
	bak3232(n, L->y, Q + offs[3], ga, GW(3), GB(3), gy);
	for (int i = 0; i < n * D; i++) gy[i] *= SATG(L->yr[i], -128, 127);
	memset(gq, 0, sizeof gq); memset(gk, 0, sizeof gk); memset(gv, 0, sizeof gv);
	for (int h = 0; h < 4; h++) {
		F kt[8][TT] AL, vt[8][TT] AL, dk[8][TT] AL = {{0}}, dv[8][TT] AL = {{0}};
		for (int t = 0; t < n; t++) for (int d = 0; d < 8; d++) { kt[d][t] = L->k[t * D + h * 8 + d]; vt[d][t] = L->v[t * D + h * 8 + d]; }
		for (int t = 0; t < n; t++) {
			F gs[TT] AL = {0}, *sf = L->soft[h][t], *hd = L->hard[h][t], dot = 0; const F *g = gy + t * D + h * 8, *q = L->q + t * D + h * 8;
			for (int d = 0; d < 8; d++) for (int j = 0; j <= t; j++) { gs[j] += g[d] * vt[d][j]; dv[d][j] += g[d] * hd[j] / 256; }
			for (int j = 0; j <= t; j++) dot += sf[j] * gs[j];
			for (int j = 0; j <= t; j++) gs[j] = sf[j] * (gs[j] - dot) / 256;
			for (int d = 0; d < 8; d++) { F a = 0; for (int j = 0; j <= t; j++) { a += gs[j] * kt[d][j]; dk[d][j] += gs[j] * q[d]; } gq[t * D + h * 8 + d] = a; }
		}
		for (int t = 0; t < n; t++) for (int d = 0; d < 8; d++) { gk[t * D + h * 8 + d] = dk[d][t]; gv[t * D + h * 8 + d] = dv[d][t]; }
	}
	for (int i = 0; i < n * D; i++) {
		gq[i] *= SATG(r_(L->aq[i] / 128), -64, 63) / 128; gk[i] *= SATG(r_(L->ak[i] / 128), -64, 63) / 128; gv[i] *= SATG(r_(L->av[i] / 64), -128, 127) / 64; }
	pen(n * D, L->aq, gq, pm / D); pen(n * D, L->ak, gk, pm / D); pen(n * D, L->av, gv, pm / D);
	bak3232(n, L->x0, Q + offs[0], gq, GW(0), GB(0), gx); bak3232(n, L->x0, Q + offs[1], gk, GW(1), GB(1), gx); bak3232(n, L->x0, Q + offs[2], gv, GW(2), GB(2), gx);
}
/* one sentence: s[0] question length + 1, s[1] whole length, then pieces. Adds to grd; returns its summed loss */
static double sentence(const unsigned char *s, F im, F pm) {
	int n = s[1] - 1, from = s[0]; const unsigned char *t = s + 2; static F sx[TT * D] AL, out[TT * D] AL; double loss = 0;
	for (int p = 0; p < n; p++) for (int d = 0; d < D; d++) { F a = qp[t[p] * D + d] + qp[P0 + p * D + d]; sx[p * D + d] = a; ly[0].x0[p * D + d] = cl(a, -128, 127); }
	fwd(n, &ly[0], qp + L0, wt + L0, ly[1].x0); fwd(n, &ly[1], qp + L0 + LS, wt + L0 + LS, out);
	memset(gx, 0, sizeof gx);
	for (int p = from; p < n; p++) {
		F a[V] AL, g[V] AL, mx = -1e9, z = 0; const F *x = out + p * D;
		for (int i = 0; i < V; i++) { F q = 0; for (int d = 0; d < D; d++) q += x[d] * qp[i * D + d]; a[i] = q + qp[H0 + i]; if (a[i] > mx) mx = a[i]; }
		for (int i = 0; i < V; i++) { g[i] = expf((a[i] - mx) / 1024); z += g[i]; }
		int y = t[p + 1]; loss -= (a[y] - mx) / 1024 - logf(z);
		for (int i = 0; i < V; i++) g[i] = (g[i] / z - (i == y)) * im / 1024;
		pen(V, a, g, im / V);
		for (int i = 0; i < V; i++) { grd[H0 + i] += g[i] * 1024; F u = g[i]; for (int d = 0; d < D; d++) { gx[p * D + d] += u * qp[i * D + d]; grd[i * D + d] += u * x[d] * 32; } }
	}
	/* layer gradients are gathered in units of the integers, and scaled in step() */
	bwd(n, &ly[1], qp + L0 + LS, grd + L0 + LS, pm); bwd(n, &ly[0], qp + L0, grd + L0, pm);
	for (int p = 0; p < n; p++) for (int d = 0; d < D; d++) { F g = gx[p * D + d] * SATG(sx[p * D + d], -128, 127) * 32; grd[t[p] * D + d] += g; grd[P0 + p * D + d] += g; }
	return loss;
}
static double batch(const unsigned char **ix) {
	long nt = 0, np = 0; double loss = 0; memset(grd, 0, sizeof grd); pensum = 0; quant();
	for (int i = 0; i < BATCH; i++) { nt += ix[i][1] - 1 - ix[i][0]; np += ix[i][1] - 1; }
	for (int i = 0; i < BATCH; i++) loss += sentence(ix[i], 1.f / nt, 1.f / np);
	for (int l = 0; l < 2; l++) for (int k = 0; k < 6; k++) { F *g = grd + L0 + l * LS + offs[k]; int w = ni[k] * no[k];
		for (int i = 0; i < w; i++) g[i] *= 64; for (int i = 0; i < no[k]; i++) g[w + i] *= 2048; }
	for (int i = 0; i < NP; i++) {            /* a weight at its limit gets none */
		F lim = i < H0 ? 127.f / 32 : i < L0 ? 1e9 : 127.f / 64; int bias = 0;
		if (i >= L0) { int o = (i - L0) % LS, k = 5; while (offs[k] > o) k--; bias = o - offs[k] >= ni[k] * no[k]; }
		if (!bias && fabsf(par[i]) > lim) grd[i] = 0;
	}
	return loss / nt;
}
int main(int c, char **v) {
	if (c < 5) return 2;
	for (int i = 0; i < 64; i++) expt[i] = floor(255 * exp(-i / 8.) + .5);
	FILE *f = fopen(v[1], "rb"); if (!f || fread(par, 4, NP, f) != NP || fgetc(f) != EOF) { fprintf(stderr, "bad %s\n", v[1]); return 2; } fclose(f);
	f = fopen(v[2], "rb"); if (!f) return 2; fseek(f, 0, SEEK_END); long n = ftell(f) / 67; rewind(f);
	unsigned char *x = malloc(n * 67); if (fread(x, 67, n, f) != (size_t)n) return 2; fclose(f);
	const unsigned char *ix[BATCH];
	if (!strcmp(v[3], "grad")) {
		for (int i = 0; i < BATCH; i++) ix[i] = x + i * 67;
		double l = batch(ix); printf("%.6f %.6f\n", l, pensum); f = fopen(v[4], "wb"); fwrite(grd, 4, NP, f); fclose(f); return 0;
	}
	int steps = atoi(v[3]); double peak = atof(v[4]), ema = 0, b1 = 1, b2 = 1; unsigned long long r = c > 5 ? 88172645463325252ull + atoi(v[5]) * 7919 : 88172645463325252ull;
	time_t t0 = time(NULL);
	for (int s = 0; s < steps; s++) {
		for (int i = 0; i < BATCH; i++) { r ^= r << 13; r ^= r >> 7; r ^= r << 17; ix[i] = x + (r % n) * 67; }
		double l = batch(ix), q = 0; ema = s ? .99 * ema + .01 * l : l;
		for (int i = 0; i < NP; i++) q += (double)grd[i] * grd[i];
		F k = q > 1 ? 1 / sqrt(q) : 1, lr = peak * fmin(1, (s + 1) / 300.) * (.02 + .98 * .5 * (1 + cos(M_PI * s / steps)));
		b1 *= .9; b2 *= .98; F c1 = lr / (1 - b1), c2 = 1 / (1 - b2);
		for (int i = 0; i < NP; i++) { F g = grd[i] * k; m1[i] = .9f * m1[i] + .1f * g; m2[i] = .98f * m2[i] + .02f * g * g; par[i] -= c1 * m1[i] / (sqrtf(m2[i] * c2) + 1e-8f); }
		if ((s + 1) % 500 == 0 || s + 1 == steps) { printf("%d %lds loss %.4f pen %.4f\n", s + 1, (long)(time(NULL) - t0), ema, pensum); fflush(stdout); }
	}
	f = fopen(v[1], "wb"); fwrite(par, 4, NP, f); return fclose(f) != 0;
}
