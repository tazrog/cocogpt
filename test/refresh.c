/* refresh.c -- does the program keep a real CoCo 2's RAM alive at double speed?
 *
 * At $FFD9 the SAM stops refreshing, so only the program's own reads and
 * writes do it. A RAM row is picked by the low address bits: 4164 chips need
 * all 128 (A0-A6) within 2 ms, 4464s all 256 (A0-A7) within 4 ms. This runs
 * the program on XRoar's 6809, bus cycle by bus cycle, and reports the longest
 * any row went without an access in that mode. Cycles that touch no RAM (dead
 * ones, I/O, vectors) do not count.
 *
 *   refresh PROGRAM.BIN WEIGHTS.BIN "KEYS"    
 * With $XMEM naming a file, WEIGHTS.BIN is ignored and the file is the CoCo
 * Nano's extended memory, at $FF50-$FF53; with $DUMP=ADDR,LEN (hex) the screen and
 * that memory are printed after every answer.
 *
 * In KEYS * is CLEAR, / is ENTER (and wait for the answer), ! is BREAK, and ~ is
 * ENTER followed 3 s later by the next key, in the middle of the thinking. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "delegate.h"
#include "part.h"
#include "mc6809/mc6809.h"
extern const struct partdb_entry mc6809_part;
static struct MC6809 *cpu;
static uint8_t ram[65536], col = 0xff;
static double now, last[256];             /* microseconds */
static double tfast, tslow; static long switches;
static int fast, down = -1, shifted; static uint16_t ipc;
struct worst { double gap; uint16_t pc; } w7, w8, at7[65536 / 16];
static const char *keys; static double next_key; static int phase, done;

static uint8_t xram[1 << 23]; static uint32_t xa;
static int scan(int c) {                  /* row * 8 + column */
	if (c == '~') return 48;
	static const char *m = "@ABCDEFGHIJKLMNOPQRSTUVWXYZ\1\2\3\4 0123456789:;,-.//*!";
	const char *p = c == '/' ? NULL : strchr(m, c);
	if (c == '/') return 48;
	if (c == '*') return 49;
	if (c == '!') return 50;
	if (c == '+') { shifted = 1; return 43; }
	return p ? (int)(p - m) : -1;
}
static uint8_t rows(void) {
	uint8_t v = 0xff;
	if (down >= 0 && !(col & (1 << (down & 7)))) v &= ~(1 << (down >> 3));
	if (shifted && !(col & 0x80)) v &= ~0x40;
	return v;
}
static void check(void) {                 /* leaving fast mode, or now and then in it */
	for (int r = 0; r < 256; r++) {
		double g = now - last[r]; if (g > w8.gap) { w8.gap = g; w8.pc = ipc; }
		g = now - (last[r] > last[r ^ 128] ? last[r] : last[r ^ 128]);
		if (g > w7.gap) { w7.gap = g; w7.pc = ipc; }
		if (g > at7[ipc >> 4].gap) { at7[ipc >> 4].gap = g; at7[ipc >> 4].pc = ipc; }
	}
}
static void mem(void *s, bool rnw, uint16_t a) {
	static unsigned n;
	double t = fast ? 0.5587 : 1.1175; now += t; if (fast) tfast += t; else tslow += t;
	if (a < 0xff00) { if (rnw) cpu->D = ram[a]; else ram[a] = cpu->D; last[a & 255] = now; }
	else if (rnw && a >= 0xff50 && a <= 0xff53) { if (a == 0xff53) { cpu->D = xram[xa]; xa = (xa + 1) & 0x7fffff; } else cpu->D = xa >> (8 * (0xff52 - a)); }
	else if (a >= 0xff50 && a <= 0xff53) { int sh = 8 * (0xff52 - a);
		if (a == 0xff53) { xram[xa] = cpu->D; xa = (xa + 1) & 0x7fffff; } else xa = ((xa & ~(0xffu << sh)) | (uint32_t)cpu->D << sh) & 0x7fffff; }
	else if (rnw) cpu->D = a == 0xff00 ? rows() : ram[a];
	else if (a == 0xff02) col = cpu->D;
	else if (a == 0xffd9) { if (!fast) { fast = 1; switches++; for (int i = 0; i < 256; i++) last[i] = now; } }
	else if (a == 0xffd8 && fast) { check(); fast = 0; }
	if (fast && (++n & 63) == 0) check();
	if ((n & 1023) == 0 || !fast) cpu->running = 0;
}
static unsigned trap, ta, tl;              /* $TRAP=PC,ADDR,LEN: print that memory whenever PC is reached */
static void hook(void *s, uint32_t pc) {
	ipc = pc;
	if (trap && pc == trap) { printf("!"); for (unsigned i = 0; i < tl; i++) printf("%02x", ram[(ta + i) & 0xffff]); puts(""); }
}
static void load(const char *f) {
	FILE *p = fopen(f, "rb"); if (!p) { perror(f); exit(2); }
	int t; while ((t = fgetc(p)) == 0) {
		int l = fgetc(p) << 8; l |= fgetc(p); int a = fgetc(p) << 8; a |= fgetc(p);
		if (fread(ram + a, 1, l, p) != (size_t)l) exit(2);
	}
	fgetc(p); fgetc(p); int e = fgetc(p) << 8; e |= fgetc(p); ram[0xfffe] = e >> 8; ram[0xffff] = e; fclose(p);
}
static void screen(void) {
	for (int i = 0x400; i < 0x600; i += 32) { char b[33] = ""; int k = 0;
		for (int j = 0; j < 32; j++) { int x = ram[i + j]; b[j] = x >= 0x80 ? '#' : x >= 0x60 ? x - 0x40 : x; if (b[j] != ' ') k = j + 1; }
		b[k] = 0; if (k) printf("|%s\n", b); }
}
int main(int c, char **v) {
	if (c < 4) return 2;
	const char *xm = getenv("XMEM"), *dump = getenv("DUMP");
	if (getenv("TRAP")) sscanf(getenv("TRAP"), "%x,%x,%x", &trap, &ta, &tl);
	load(v[1]); FILE *p = fopen(xm ? xm : v[2], "rb"); if (!p || !fread(xm ? xram : ram + 0x8000, 1, xm ? sizeof xram : 0x7f00, p)) return 2;
	fclose(p); keys = v[3];
	struct part *pt = mc6809_part.funcs->allocate(); cpu = (struct MC6809 *)pt; mc6809_part.funcs->initialise(pt, NULL);
	cpu->mem_cycle = DELEGATE_AS2(void, bool, uint16, mem, NULL); cpu->instruction_hook = DELEGATE_AS1(void, uint32, hook, NULL);
	cpu->reset(cpu); next_key = 100e3;
	double limit = 900e6;
	while (now < limit) {
		cpu->running = 1; cpu->run(cpu);
		if (now >= next_key) {            /* 40 ms down, 40 ms up; ENTER then waits for the answer */
			if (phase == 0 && *keys) { shifted = 0; down = scan(*keys); phase = 1; next_key = now + (*keys == '!' || *keys == '*' ? 300e3 : 40e3); }
			else if (phase == 1) { down = -1; shifted = 0; phase = 0; next_key = now + 40e3;
				if (*keys == '~') next_key = now + 3e6;
				if (*keys++ == '/') { phase = 2; next_key = now + 500e3; } }
			else if (phase == 2) {        /* ">" on the cursor's line again: answered */
				int line = 0; for (int i = 0x400; i < 0x600; i += 32) if (ram[i] == 0x7e && ram[i + 1] == 0x60 && (ram[i + 2] == 0x60 || ram[i + 2] == 0x8f) && ram[i + 3] == 0x60) line = 1;
				static int seen; seen = line ? seen + 1 : 0;   /* twice: not a glimpse of a scroll */
				next_key = now + 100e3; if (seen >= 2) { seen = 0; phase = 0;
					if (dump) { unsigned da, dl; sscanf(dump, "%x,%x", &da, &dl); printf("@%.2f ", now / 1e6); for (unsigned i = 0; i < dl; i++) printf("%02x", ram[da + i]); puts(""); screen(); } if (!*keys) break; }
			}
		}
	}
	screen();
	printf("fast %.1f s in %ld spells, normal %.1f s\n", tfast / 1e6, switches, tslow / 1e6);
	printf("longest gap: 128 rows %.2f ms at $%04x (limit 2), 256 rows %.2f ms at $%04x (limit 4)\n", w7.gap / 1e3, w7.pc, w8.gap / 1e3, w8.pc);
	if (getenv("WHERE")) for (int i = 0; i < 4096; i++) if (at7[i].gap > atof(getenv("WHERE")) * 1000) printf("  $%04x %.2f ms\n", at7[i].pc, at7[i].gap / 1e3);
	return !(now < limit && w7.gap <= 2000 && w8.gap <= 4000);
}
