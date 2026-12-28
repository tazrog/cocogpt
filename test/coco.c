/* coco.c -- a 64K CoCo 2 with four disk drives, just enough of one to test programs on.
 *
 *   coco ROMDIR < script        ROMDIR has bas13.rom extbas11.rom DECB11.ROM
 *
 * The 6809 is counted cycle by cycle; the PIA's keyboard and 60 Hz interrupt, the SAM's all-RAM and
 * double speed switches and the WD1793 (instant) are there; no sound, no graphics.
 * Script lines:
 *   mount N FILE     (no FILE: take the disk out; an empty drive is one that is not there)
 *   keep N FILE      write the disk out, as it is now
 *   protect N        make it read-only
 *   type TEXT        \r is ENTER, \b BREAK (held until seen), \c CLEAR, \u \d \l \R arrows
 *   wait SECONDS TEXT   run until TEXT is on the screen (lines run together); fails after SECONDS
 *   run SECONDS      go on for that long
 *   answer SECONDS   run until the "> " prompt is back at the cursor
 *   screen           print it
 *   dump ADDR LEN    hex, of RAM
 *   poke ADDR HEX
 *   load ADDR FILE   put a file into RAM
 *   refresh          the longest any RAM row went untouched at double speed, in ms (128 rows, 256 rows)
 *   time             seconds of CoCo time so far
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16;
static u8 ram[65536], rom[32768], *dsk[4]; static long dlen[4];
static int allram, fast; static double now, last[256], w7, w8; static unsigned long ncy; static long tick60;
static u8 A, B, DP, CC; static u16 X, Y, U, S, PC; static int cy;
#define Dr ((A << 8) | B)
static void setD(u16 v) { A = v >> 8; B = v; }
/* ---- keys, PIA, disk ---- */
static int kdown = -1, kshift; static u8 col = 0xff, cr[4], ddr[4]; static int vsync, irq, nmi_in;
static u8 dreg, fst, ftrk, fsec, *fp; static int fleft, wleft, prot[4];
static int drv(void) { return dreg & 1 ? 0 : dreg & 2 ? 1 : dreg & 4 ? 2 : dreg & 64 ? 3 : -1; }
static u8 rows(void) {
	u8 v = 0xff;
	if (kdown >= 0 && !(col & (1 << (kdown & 7)))) v &= ~(1 << (kdown >> 3));
	if (kshift && !(col & 0x80)) v &= ~0x40;
	return v;
}
static u8 io_rd(u16 a) {
	if (a < 0xff20) a &= 0xff03;                 /* the PIA repeats */
	if (a == 0xff00) return cr[0] & 4 ? rows() : ddr[0];
	if (a == 0xff01) return cr[0] & 0x3f;
	if (a == 0xff02) { if (cr[1] & 4) { vsync = 0; return col; } return ddr[1]; }
	if (a == 0xff03) return (cr[1] & 0x3f) | (vsync ? 0x80 : 0);
	if (a == 0xff48) return fst | (fleft || wleft ? 3 : 0);
	if (a == 0xff49) return ftrk; if (a == 0xff4a) return fsec;
	if (a == 0xff4b) { if (!fleft) return 0; u8 v = *fp++; if (!--fleft && dreg & 0x20) nmi_in = 25; return v; }

	return 0;
}
static void check(void) { for (int r = 0; r < 256; r++) { double g = now - last[r]; if (g > w8) w8 = g; double o = last[r ^ 128]; g = now - (last[r] > o ? last[r] : o); if (g > w7) w7 = g; } }
static void io_wr(u16 a, u8 v) {
	if (a < 0xff20) a &= 0xff03;
	if (a == 0xff00) { if (!(cr[0] & 4)) ddr[0] = v; }
	else if (a == 0xff01) cr[0] = v;
	else if (a == 0xff02) { if (cr[1] & 4) col = v; else ddr[1] = v; }
	else if (a == 0xff03) cr[1] = v;
	else if (a == 0xff40) dreg = v;
	else if (a == 0xff49) ftrk = v; else if (a == 0xff4a) fsec = v;
	else if (a == 0xff4b) { ram[0xff4b] = v; if (wleft) { *fp++ = v; if (!--wleft && dreg & 0x20) nmi_in = 25; } }
	else if (a == 0xff48) {
		int d = drv(); fst = 0; fleft = wleft = 0; u8 c = v & 0xf0;
		if (c == 0xd0) return;
		if (d < 0 || !dsk[d]) { fst = 0x80; return; }
		if (c == 0x00) ftrk = 0; else if (c == 0x10) ftrk = ram[0xff4b];
		else if (c == 0x80) { long o = ((long)ftrk * 18 + fsec - 1) * 256; if (fsec < 1 || fsec > 18 || o + 256 > dlen[d]) { fst = 0x10; if (dreg & 0x20) nmi_in = 60; } else { fp = dsk[d] + o; fleft = 256; } }
		else if (c == 0xa0) { long o = ((long)ftrk * 18 + fsec - 1) * 256; int bad = fsec < 1 || fsec > 18 || o + 256 > dlen[d]; if (bad || prot[d]) { fst = bad ? 0x10 : 0x40; if (dreg & 0x20) nmi_in = 60; } else { fp = dsk[d] + o; wleft = 256; } }
		else { fprintf(stderr, "disk command %02x\n", v); exit(3); }
	}
	else if (a == 0xffde) allram = 0; else if (a == 0xffdf) allram = 1;
	else if (a == 0xffd9) { if (!fast) { fast = 1; for (int i = 0; i < 256; i++) last[i] = now; } }
	else if (a == 0xffd8 && fast) { check(); fast = 0; }
}
static inline double us(void) { return fast ? .5587 : 1.1175; }
static u8 rd(u16 a) {
	if (a < 0x8000 || (allram && a < 0xff00)) { last[a & 255] = now; return ram[a]; }
	if (a >= 0xfff0) return rom[a - 0xc000];          /* the vectors are Color BASIC's own */
	return a >= 0xff00 ? io_rd(a) : rom[a - 0x8000];
}
static void wr(u16 a, u8 v) { if (a >= 0xff00) io_wr(a, v); else if (a < 0x8000 || allram) { ram[a] = v; last[a & 255] = now; } }
static u16 rd2(u16 a) { u16 h = rd(a); return h << 8 | rd(a + 1); }
static void wr2(u16 a, u16 v) { wr(a, v >> 8); wr(a + 1, v); }
/* ---- the 6809 ---- */
enum { C_ = 1, V_ = 2, Z_ = 4, N_ = 8, I_ = 16, H_ = 32, F_ = 64, E_ = 128 };
static void fl(int m, int on) { if (on) CC |= m; else CC &= ~m; }
static u8 nz8(u8 v) { fl(N_, v & 0x80); fl(Z_, !v); return v; }
static u16 nz16(u16 v) { fl(N_, v & 0x8000); fl(Z_, !v); return v; }
static u8 ld8(u8 v) { CC &= ~V_; return nz8(v); }
static u16 ld16(u16 v) { CC &= ~V_; return nz16(v); }
static u8 add8(u8 a, u8 b, int c) { int r = a + b + c; fl(C_, r > 255); fl(V_, (a ^ r) & (b ^ r) & 0x80); fl(H_, (a ^ b ^ r) & 16); return nz8(r); }
static u8 sub8(u8 a, u8 b, int c) { int r = a - b - c; fl(C_, r < 0); fl(V_, (a ^ b) & (a ^ r) & 0x80); return nz8(r); }
static u16 add16(u16 a, u16 b) { int r = a + b; fl(C_, r > 65535); fl(V_, (a ^ r) & (b ^ r) & 0x8000); return nz16(r); }
static u16 sub16(u16 a, u16 b) { int r = a - b; fl(C_, r < 0); fl(V_, (a ^ b) & (a ^ r) & 0x8000); return nz16(r); }
static u8 f8(void) { return rd(PC++); }
static u16 f16(void) { u16 v = rd2(PC); PC += 2; return v; }
static void ps(u8 v) { wr(--S, v); }
static void ps2(u16 v) { ps(v); ps(v >> 8); }
static u8 pl(void) { return rd(S++); }
static u16 pl2(void) { u16 h = pl(); return h << 8 | pl(); }
static u16 *ireg[4] = { &X, &Y, &U, &S };
static u16 idx(void) {
	u8 p = f8(); u16 *r = ireg[p >> 5 & 3], e = 0;
	if (!(p & 0x80)) { cy += 1; return *r + ((p & 31) ^ 16) - 16; }
	switch (p & 15) {
	case 0: e = *r; *r += 1; cy += 2; break; case 1: e = *r; *r += 2; cy += 3; break;
	case 2: *r -= 1; e = *r; cy += 2; break; case 3: *r -= 2; e = *r; cy += 3; break;
	case 4: e = *r; break; case 5: e = *r + (int8_t)B; cy += 1; break; case 6: e = *r + (int8_t)A; cy += 1; break;
	case 8: e = *r + (int8_t)f8(); cy += 1; break; case 9: e = f16(); e += *r; cy += 4; break; case 11: e = *r + Dr; cy += 4; break;
	case 12: { int8_t o = f8(); e = PC + o; cy += 1; break; } case 13: { u16 o = f16(); e = PC + o; cy += 5; break; }
	case 15: e = f16(); cy += 2; break;
	default: fprintf(stderr, "bad index %02x at %04x\n", p, PC); exit(3);
	}
	if (p & 16) { e = rd2(e); cy += 3; }
	return e;
}
static u16 rget(int r) { switch (r) { case 0: return Dr; case 1: return X; case 2: return Y; case 3: return U; case 4: return S; case 5: return PC; case 8: return A | 0xff00; case 9: return B | 0xff00; case 10: return CC | 0xff00; case 11: return DP | 0xff00; } return 0xffff; }
static void rset(int r, u16 v) { switch (r) { case 0: setD(v); break; case 1: X = v; break; case 2: Y = v; break; case 3: U = v; break; case 4: S = v; break; case 5: PC = v; break; case 8: A = v; break; case 9: B = v; break; case 10: CC = v; break; case 11: DP = v; } }
static void push(u16 *s, u16 other, u8 m) {
#define P1(v) (wr(--*s, (v)), cy++)
#define P2(v) do { u16 q = (v); P1(q); P1(q >> 8); } while (0)
	if (m & 128) P2(PC); if (m & 64) P2(other); if (m & 32) P2(Y); if (m & 16) P2(X); if (m & 8) P1(DP); if (m & 4) P1(B); if (m & 2) P1(A); if (m & 1) P1(CC);
}
static void pull(u16 *s, u16 *other, u8 m) {
#define G1 (cy++, rd((*s)++))
#define G2(v) do { u16 h = G1; h = h << 8 | G1; v = h; } while (0)
	if (m & 1) CC = G1; if (m & 2) A = G1; if (m & 4) B = G1; if (m & 8) DP = G1; if (m & 16) G2(X); if (m & 32) G2(Y); if (m & 64) G2(*other); if (m & 128) G2(PC);
}
static void intr(u16 vec, int all, u8 mask) { if (all) { CC |= E_; push(&S, U, 0xff); } else { CC &= ~E_; push(&S, U, 0x81); } CC |= mask; PC = rd2(vec); cy += 7; }
static int cond(int c) {
	int n = !!(CC & N_), z = !!(CC & Z_), v = !!(CC & V_), k = CC & C_, r;
	switch (c >> 1) { case 0: r = 1; break; case 1: r = !(k || z); break; case 2: r = !k; break; case 3: r = !z; break; case 4: r = !v; break; case 5: r = !n; break; case 6: r = n == v; break; default: r = !z && n == v; }
	return c & 1 ? !r : r;
}
static u8 rmw(int op, u8 v) {
	u8 r; int c = CC & C_;
	switch (op) {
	case 0: return sub8(0, v, 0);
	case 3: r = ~v; CC |= C_; CC &= ~V_; return nz8(r);
	case 4: fl(C_, v & 1); return nz8(v >> 1);
	case 6: fl(C_, v & 1); return nz8(v >> 1 | c << 7);
	case 7: fl(C_, v & 1); return nz8(v >> 1 | (v & 0x80));
	case 8: fl(C_, v & 128); fl(V_, (v ^ v << 1) & 128); return nz8(v << 1);
	case 9: fl(C_, v & 128); fl(V_, (v ^ v << 1) & 128); return nz8(v << 1 | c);
	case 10: fl(V_, v == 0x80); return nz8(v - 1);
	case 12: fl(V_, v == 0x7f); return nz8(v + 1);
	case 13: CC &= ~V_; return nz8(v);
	case 15: CC &= ~(N_ | V_ | C_); CC |= Z_; return 0;
	}
	fprintf(stderr, "bad op at %04x\n", PC); exit(3);
}
static void step(void) {
	u16 pc0 = PC; int op = f8(), pg = 0; cy = 0;
	while (op == 0x10 || op == 0x11) { pg = op; op = f8(); cy = 1; }
	int hi = op >> 4, lo = op & 15; u16 ea = 0;
	if (hi == 0 || hi == 6 || hi == 7) {
		if (hi == 0) { ea = DP << 8 | f8(); cy += 6; } else if (hi == 6) { cy += 6; ea = idx(); } else { ea = f16(); cy += 7; }
		if (lo == 14) { PC = ea; cy -= 3; return; }
		u8 v = lo == 15 ? 0 : rd(ea); v = rmw(lo, v); if (lo != 13) wr(ea, v); return;
	}
	if (hi == 4) { cy += 2; u8 v = rmw(lo, A); if (lo != 13) A = v; return; }
	if (hi == 5) { cy += 2; u8 v = rmw(lo, B); if (lo != 13) B = v; return; }
	if (hi == 2) { if (pg) { u16 o = f16(); cy += 4; if (cond(lo)) { PC += o; cy++; } } else { int8_t o = f8(); cy += 3; if (cond(lo)) PC += o; } return; }
	if (hi == 1) switch (lo) {
		case 2: cy += 2; return; case 3: cy += 4; if (!irq && !nmi_in) { PC = pc0; } return;
		case 6: { u16 o = f16(); PC += o; cy += 5; return; } case 7: { u16 o = f16(); ps2(PC); PC += o; cy += 9; return; }
		case 9: { int c = CC & C_, a = 0; if ((A & 15) > 9 || CC & H_) a = 6; if (A > 0x99 || c || (A > 0x8f && (A & 15) > 9)) a |= 0x60; int r = A + a; fl(C_, c || r > 255); A = nz8(r); cy += 2; return; }
		case 10: CC |= f8(); cy += 3; return; case 12: CC &= f8(); cy += 3; return; case 13: A = B & 128 ? 255 : 0; nz16(Dr); cy += 2; return;
		case 14: { u8 p = f8(); u16 a = rget(p >> 4), b = rget(p & 15); rset(p >> 4, b); rset(p & 15, a); cy += 8; return; }
		case 15: { u8 p = f8(); rset(p & 15, rget(p >> 4)); cy += 6; return; }
	}
	if (hi == 3) switch (lo) {
		case 0: cy += 4; X = idx(); fl(Z_, !X); return; case 1: cy += 4; Y = idx(); fl(Z_, !Y); return; case 2: cy += 4; S = idx(); return; case 3: cy += 4; U = idx(); return;
		case 4: { u8 m = f8(); cy += 5; push(&S, U, m); return; } case 5: { u8 m = f8(); cy += 5; pull(&S, &U, m); return; }
		case 6: { u8 m = f8(); cy += 5; push(&U, S, m); return; } case 7: { u8 m = f8(); cy += 5; pull(&U, &S, m); return; }
		case 9: PC = pl2(); cy += 5; return; case 10: X += B; cy += 3; return;
		case 11: CC = pl(); cy += 6; if (CC & E_) { pull(&S, &U, 0xfe); cy -= 3; } else PC = pl2(); return;
		case 13: { u16 r = A * B; setD(r); fl(Z_, !r); fl(C_, r & 128); cy += 11; return; }
		case 15: { int v = pg == 0x10 ? 0xfff4 : pg ? 0xfff2 : 0xfffa; intr(v, 1, pg ? 0 : I_ | F_); return; }
	}
	if (hi < 8) { fprintf(stderr, "bad op %02x at %04x\n", op, pc0); exit(3); }
	int mode = hi & 3, two = lo == 3 || lo >= 12 || lo == 13, st = lo == 7 || lo == 15 || (lo == 13 && hi >= 12), b = hi >= 12;
	static const int c8[4] = { 2, 4, 4, 5 }, c16[4] = { 3, 5, 5, 6 }, ca[4] = { 4, 6, 6, 7 }, cj[4] = { 7, 7, 7, 8 };
	int arith = lo == 3 || (lo == 12 && !b), jsr = lo == 13 && !b;
	cy += jsr ? cj[mode] : arith ? ca[mode] : two ? c16[mode] : c8[mode];
	if (mode == 0) { if (jsr) { int8_t o = f8(); ps2(PC); PC += o; return; } ea = PC; PC += two ? 2 : 1; }
	else if (mode == 1) ea = DP << 8 | f8(); else if (mode == 2) ea = idx(); else ea = f16();
	if (jsr) { ps2(PC); PC = ea; return; }
	if (two) {
		if (st) { u16 v = lo == 13 ? Dr : b ? (pg ? S : U) : (pg ? Y : X); wr2(ea, ld16(v)); return; }
		u16 v = rd2(ea);
		if (lo == 3) { if (pg == 0x10) sub16(Dr, v); else if (pg) sub16(U, v); else setD(b ? add16(Dr, v) : sub16(Dr, v)); }
		else if (lo == 12) { if (b) setD(ld16(v)); else sub16(pg == 0x10 ? Y : pg ? S : X, v); }
		else { v = ld16(v); if (b) { if (pg) S = v; else U = v; } else if (pg) Y = v; else X = v; }
		return;
	}
	u8 *r = b ? &B : &A;
	if (st) { wr(ea, ld8(*r)); return; }
	u8 v = rd(ea);
	switch (lo) {
	case 0: *r = sub8(*r, v, 0); break; case 1: sub8(*r, v, 0); break; case 2: *r = sub8(*r, v, CC & C_); break; case 4: *r = ld8(*r & v); break; case 5: ld8(*r & v); break;
	case 6: *r = ld8(v); break; case 8: *r = ld8(*r ^ v); break; case 9: *r = add8(*r, v, CC & C_); break; case 10: *r = ld8(*r | v); break; case 11: *r = add8(*r, v, 0); break;
	}
}
static void run1(void) {
	step(); now += cy * us(); ncy += cy;
	static int k; if (fast && (k += cy) > 64) { k = 0; check(); }
	if ((long)(now / 16683) != tick60) { tick60 = now / 16683; vsync = 1; }
	irq = vsync && cr[1] & 1;
	if (nmi_in && (nmi_in -= cy) <= 0) { nmi_in = 0; intr(0xfffc, 1, I_ | F_); }
	else if (irq && !(CC & I_)) intr(0xfff8, 1, I_);
}
static void run(double sec) { double t = now + sec * 1e6; while (now < t) run1(); }
/* ---- the script ---- */
static void scr(char *o) { for (int i = 0; i < 512; i++) { int c = ram[0x400 + i]; o[i] = c >= 0x80 ? '#' : c >= 0x60 ? c - 0x40 : c < 0x20 ? c + 0x40 : c; } o[512] = 0; }
static void key(int k, int sh, double d) { kdown = k; kshift = sh; run(d); kdown = -1; kshift = 0; run(.05); }
static void type(const char *t) {
	static const char *m = "@ABCDEFGHIJKLMNOPQRSTUVWXYZ\1\2\3\4 0123456789:;,-./", *s = "!\"#$%&'()*+<=>?", *sb = "123456789:;,-./";
	for (; *t; t++) {
		if (*t == '\\') { t++; static const char *ar = "udlR"; const char *w = strchr(ar, *t); key(w ? 27 + (int)(w - ar) : *t == 'r' ? 48 : *t == 'c' ? 49 : 50, 0, w || *t == 'r' ? .05 : .4); continue; }
		const char *p = strchr(s, *t); int sh = p != NULL; char c = sh ? sb[p - s] : *t; p = strchr(m, c); if (p) key(p - m, sh, .05);
	}
}
static int prompt(void) { for (int i = 0x400; i < 0x600; i += 32) if (ram[i] == 0x7e && ram[i + 1] == 0x60 && (ram[i + 2] == 0x60 || ram[i + 2] == 0x8f) && ram[i + 3] == 0x60) return 1; return 0; }
static void show(void) { char o[513]; scr(o); for (int i = 0; i < 16; i++) printf("|%.32s|\n", o + i * 32); fflush(stdout); }
static void rfile(const char *d, const char *n, u8 *to, long len) { char p[1024]; snprintf(p, sizeof p, "%s/%s", d, n); FILE *f = fopen(p, "rb"); if (!f || (long)fread(to, 1, len, f) < len) { perror(p); exit(2); } fclose(f); }
int main(int c, char **v) {
	if (c < 2) return 2;
	memset(rom, 0xff, sizeof rom); rfile(v[1], "extbas11.rom", rom, 8192); rfile(v[1], "bas13.rom", rom + 0x2000, 8192); rfile(v[1], "DECB11.ROM", rom + 0x4000, 8192);
	static u8 vec[16]; memcpy(vec, rom + 0x3ff0, 16); memmove(rom + 0x3ff0, vec, 16);
	CC = I_ | F_; PC = rd2(0xfffe); char l[1200];
	while (fgets(l, sizeof l, stdin)) {
		l[strcspn(l, "\n")] = 0; char *a = strchr(l, ' '); if (a) *a++ = 0; else a = l + strlen(l);
		if (!strcmp(l, "mount")) { int d = a[0] - '0'; free(dsk[d]); dsk[d] = NULL; if (a[1]) { FILE *f = fopen(a + 2, "rb"); if (!f) { perror(a + 2); return 2; } fseek(f, 0, SEEK_END); dlen[d] = ftell(f); rewind(f); dsk[d] = malloc(dlen[d]); if (fread(dsk[d], 1, dlen[d], f) != (size_t)dlen[d]) return 2; fclose(f); } }
		else if (!strcmp(l, "keep")) { int d = a[0] - '0'; FILE *f = fopen(a + 2, "wb"); if (!f || !dsk[d]) return 2; fwrite(dsk[d], 1, dlen[d], f); fclose(f); }
		else if (!strcmp(l, "protect")) prot[a[0] - '0'] = 1;
		else if (!strcmp(l, "type")) type(a);
		else if (!strcmp(l, "run")) run(atof(a));
		else if (!strcmp(l, "wait")) { char *t; double s = strtod(a, &t), end = now + s * 1e6; char o[513]; t++; do { if (now > end) { printf("TIMEOUT waiting for %s, pc %04x\n", t, PC); show(); return 1; } run(.05); scr(o); } while (!strstr(o, t)); }
		else if (!strcmp(l, "answer")) { double end = now + atof(a) * 1e6; int n = 0; run(.3); while (n < 2) { if (now > end) { printf("TIMEOUT waiting for the prompt, pc %04x\n", PC); show(); return 1; } run(.05); n = prompt() ? n + 1 : 0; } }
		else if (!strcmp(l, "screen")) show();
		else if (!strcmp(l, "dump")) { unsigned x, n; sscanf(a, "%x %x", &x, &n); printf("%04x:", x); while (n--) printf("%02x", ram[x++ & 0xffff]); puts(""); }
		else if (!strcmp(l, "poke")) { unsigned x, b; int k; sscanf(a, "%x %n", &x, &k); a += k; while (sscanf(a, "%2x", &b) == 1) { ram[x++] = b; a += 2; } }
		else if (!strcmp(l, "load")) { char *f = strchr(a, ' ') + 1; unsigned x = strtoul(a, NULL, 16); FILE *p = fopen(f, "rb"); if (!p) { perror(f); return 2; } if (!fread(ram + x, 1, 0xff00 - x, p)) return 2; fclose(p); }
		else if (!strcmp(l, "refresh")) printf("refresh %.2f %.2f\n", w7 / 1e3, w8 / 1e3);
		else if (!strcmp(l, "time")) printf("time %.2f\n", now / 1e6);
		else if (*l && *l != '#') { fprintf(stderr, "what is %s?\n", l); return 2; }
	}
	return 0;
}
