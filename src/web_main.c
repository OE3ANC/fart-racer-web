/* SPDX-License-Identifier: GPL-3.0-or-later */
/*
 * web_main.c: FART Racer for the browser. The game itself is upstream's
 * racer.c, unchanged: it is included here, so that this file can see its
 * state. What is added is the demo: one driver and one track, the others are
 * shown grey and can not be taken until web_unlock(1).
 *
 * JavaScript calls web_frame() for a picture of 160 x 128 pixels and
 * web_audio() for sound, and tells the keys with web_press().
 */
#include <emscripten.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* racer.c takes its pictures in with .incbin in ELF assembly, which there is
 * not for WebAssembly: that one line becomes nothing, #embed does it here.
 * The headers above are already in, so nothing else loses its __asm__. */
#define __asm__(x) _Static_assert(1, "")
#include "racer.c"
#undef __asm__

const uint8_t racer_assets[] = {
#embed "racer_assets.bin"
};

#define FREE_DRIVER 0 /* Mr. Nibble */
#define FREE_TRACK 0  /* SOTA HILLS */

static rgb screen[W * H];
static short pcm[4800];
static bool unlocked;
static double cheer_to; /* "unlocked" is shown until then */
static double nope_to;  /* a locked one was wanted */

static bool locked_now(void)
{
    return !unlocked && !demo && ((st == R_CHOICE && me != FREE_DRIVER) || (st == R_TRACK && track != FREE_TRACK));
}

/* nothing of the locked tracks is built, and no demo race runs on them */
static void keep_free(void)
{
    if (unlocked)
        return;
    if (st == R_TITLE || st == R_TRACK)
        atomic_store(&wanted, FREE_TRACK);
    if (st == R_TITLE && !demo) {
        me = me > 2 ? FREE_DRIVER : me;
        if (track != FREE_TRACK)
            track = FREE_TRACK;
    }
}

static void grey(int x0, int y0, int w, int h)
{
    for (int y = y0; y < y0 + h && y < H; y++)
        for (int x = x0; x < x0 + w && x < W; x++) {
            rgb *p = &fb[y * W + x];
            const int l = (p->r * 3 + p->g * 6 + p->b) / 10;
            *p = col(l * 46 / 100 + 14, l * 46 / 100 + 16, l * 50 / 100 + 26);
        }
}

static void padlock(int x, int y)
{
    const rgb dark = col(16, 18, 40), steel = col(200, 206, 222), gold = col(255, 206, 40), shine = col(255, 240, 160);

    box(x + 3, y - 1, 12, 11, dark); /* the shackle */
    box(x + 4, y, 10, 10, steel);
    box(x + 7, y + 3, 4, 7, dark);
    box(x - 1, y + 8, 20, 15, dark); /* the body */
    box(x, y + 9, 18, 13, gold);
    box(x + 1, y + 10, 16, 2, shine);
    box(x + 8, y + 13, 2, 3, dark);
    box(x + 7, y + 15, 4, 3, dark);
}

static void lock_draw(void)
{
    const rgb white = col(255, 255, 255), red = col(255, 90, 80), dim = col(190, 198, 224);
    const bool blink = clk < nope_to && fmod(clk, 0.2) < 0.1;

    if (st == R_CHOICE) {
        grey(0, 14, W, 92);
        padlock(37, 40);
        box(0, 106, W, 22, col(16, 18, 40));
        cstr(105, 1, blink ? white : red, "LOCKED IN THIS DEMO");
        cstr(116, 1, dim, "\3 \4 Mr. Nibble is free");
    } else {
        grey(0, 14, W, 70);
        padlock(71, 30);
        box(0, 106, W, 22, col(16, 18, 40));
        cstr(106, 1, blink ? white : red, "LOCKED IN THIS DEMO");
        cstr(116, 1, dim, "\3 \4 SOTA HILLS is free");
    }
}

EMSCRIPTEN_KEEPALIVE void web_init(int unlocked_)
{
    unlocked = unlocked_ != 0;
    racer_start();
    if (!unlocked) { /* whatever was saved */
        me = FREE_DRIVER;
        track = FREE_TRACK;
        atomic_store(&wanted, FREE_TRACK);
    }
}

/* the code was typed */
EMSCRIPTEN_KEEPALIVE void web_unlock(int on)
{
    if (on && !unlocked) {
        cheer_to = clk + 3.5;
        atomic_fetch_add(&rs.win, 1);
    }
    unlocked = on != 0;
    if (!unlocked && st != R_COUNT && st != R_RACE && st != R_PAUSE && st != R_END) {
        me = FREE_DRIVER;
        track = FREE_TRACK;
    }
}

EMSCRIPTEN_KEEPALIVE int web_unlocked(void)
{
    return unlocked;
}

/* R_TITLE ... R_END, and 16 while the demo race runs */
EMSCRIPTEN_KEEPALIVE int web_state(void)
{
    return (int)st | (demo ? 16 : 0);
}

EMSCRIPTEN_KEEPALIVE void web_press(int p)
{
    if (p < RP_ENT || p > RP_DOWN)
        return;
    if (p == RP_ENT && locked_now()) {
        nope_to = clk + 0.8;
        demo_at = clk + DEMO_S;
        atomic_fetch_add(&rs.bump, 1);
        return;
    }
    if (!racer_press((enum racer_press)p)) { /* "leave": there is no menu behind it here */
        st = R_TITLE;
        demo_at = clk + DEMO_S;
    }
    keep_free();
}

/* held: bit 0 left, 1 right, 2 brake, 3 PTT. Returns 160 x 128 pixels R, G, B, A */
EMSCRIPTEN_KEEPALIVE const void *web_frame(double dt, int held)
{
    const struct racer_held h = { held & 1, held & 2, held & 4, held & 8 };

    keep_free();
    racer_frame(dt, &h, screen);
    keep_free();
    if (locked_now())
        lock_draw();
    if (clk < cheer_to) {
        const rgb gold = col(255, 214, 60), white = col(255, 255, 255);

        shade(0, 44, W, 42, 0.8f);
        cstr(47, 2, fmod(clk, 0.3) < 0.15 ? white : gold, "UNLOCKED!");
        cstr(72, 1, white, "all drivers, all tracks");
    }
    return screen;
}

/* n samples (at most 4800), 48 kHz mono, 16 bits */
EMSCRIPTEN_KEEPALIVE const void *web_audio(int n)
{
    if (n > (int)(sizeof(pcm) / sizeof(pcm[0])))
        n = (int)(sizeof(pcm) / sizeof(pcm[0]));
    racer_synth(pcm, n);
    return pcm;
}
