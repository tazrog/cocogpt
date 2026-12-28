/* novsync.c -- preloaded by test_coco.py: the emulator's window without vsync,
 * so that a --script runs as fast as the PC can go. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
void *SDL_CreateRenderer(void *w, int i, uint32_t flags) {
	void *(*real)(void *, int, uint32_t) = (void *(*)(void *, int, uint32_t))dlsym(RTLD_NEXT, "SDL_CreateRenderer");
	return real(w, i, flags & ~4u);     /* SDL_RENDERER_PRESENTVSYNC */
}
