/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * PC test of upd_core.c: the power goes off at every single flash step of an update (and again at a random
 * step of the recovery), with damaged half-written pages and random RAM. After each one the dryer must
 * start the whole old or the whole new program by itself, with no laptop, and take a new update.
 *   gcc -O2 test_cuts.c upd_core.c -o test_cuts && ./test_cuts <part> <parts> [old image] [new image]
 * Without images it uses made-up programs that fill the whole space. */
#include "upd.h"
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static u32 F32[FLASH_SZ / 4]; static u8 *const F = (u8 *)F32;
const u8 *const flash = (const u8 *)F32;
static u8 oldapp[APP_N * PAGE], newapp[APP_N * PAGE], fixed0[PAGE], fixedU[3 * PAGE], fixedD[2 * PAGE], start[FLASH_SZ];
static jmp_buf out;
enum { X_CUT = 1, X_RUN, X_LEAVE, X_STUCK };
static u32 ops, cut_at, now, fansoff; static u32 rs = 1;
static u32 rnd(void) { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return rs; }

/* ---- laptop: sends the next frame when the last one is answered; silent when plugged = 0 ---- */
static int plugged, step, nakd; static u8 q[2200]; static u32 qn, qi; static u8 rx[2200]; static u32 rn;
static u32 crcnew, badcrc, last_st, corrupt;
static void send(u8 t, const u8 *p, u32 n)
{
    static u8 h[2200]; u32 c;
    memcpy(h, "FPU\1", 4); h[4] = t; h[5] = (u8)step; h[6] = (u8)n; h[7] = (u8)(n >> 8);
    if (n) memcpy(h + 8, p, n);
    c = crc32(0, h + 4, n + 4); memcpy(h + 8 + n, &c, 4);
    if (corrupt && !(rnd() % corrupt)) h[rnd() % (n + 12)] ^= (u8)(1u << (rnd() & 7));
    memcpy(q, h, n + 12); qn = n + 12; qi = 0;
}
static void next(void)
{
    u8 b[PAGE + 4]; u32 k;
    if (step == 0) send('K', (const u8 *)KNOCK, KNOCK_LEN);
    else if (step <= (int)APP_N) { k = (u32)step - 1; memcpy(b, &k, 4); memcpy(b + 4, newapp + k * PAGE, PAGE); send('W', b, PAGE + 4); }
    else if (step == APP_N + 1) { memset(b, 0, 40); k = crcnew ^ badcrc; memcpy(b, &k, 4); k = crc32(0, F, PAGE); memcpy(b + 4, &k, 4); strcpy((char *)b + 8, "new"); send('C', b, 40); }
    else if (step == APP_N + 2) send('G', 0, 0);
}
static void answer(u8 t, const u8 *p) { if (t == 'n') { nakd++; next(); return; } if (t == 'i' || t == 'a') { if (t == 'a') last_st = p[0]; if (t == 'a' && p[0]) { plugged = 0; return; } step++; next(); } }

/* ---- the chip ---- */
static void op(void) { if (++ops == cut_at) longjmp(out, X_CUT); }
int hw_erase(u32 page)
{
    u32 i, *w = F32 + page * PAGE / 4;
    if (page < APP_P || page > REC_B) { printf("ERASE OUTSIDE: page %u\n", page); exit(1); }
    if (ops + 1 == cut_at) for (i = 0; i < PAGE / 4; i++) switch (rnd() % 3) { case 0: w[i] = 0xFFFFFFFF; break; case 1: w[i] |= rnd(); }
    op(); memset(w, 0xFF, PAGE); now += 40; return 0;
}
int hw_word(u32 off, u32 v)
{
    if (off < PAGE || off >= (REC_B + 1) * PAGE) { printf("WRITE OUTSIDE: %x\n", off); exit(1); }
    if (F32[off / 4] != 0xFFFFFFFF) { printf("WRITE ON NON-BLANK: %x\n", off); exit(1); }
    if (ops + 1 == cut_at && rnd() % 3) F32[off / 4] = v | (rnd() % 2 ? rnd() : 0);
    op(); F32[off / 4] = v; return 0;
}
static u32 tick;
u32 hw_ms(void) { if (!(++tick & 7)) now++; return now; }
int hw_get(void) { if (!plugged || qi >= qn) return -1; return rnd() & 1 ? q[qi++] : -1; }
void hw_put(u8 b)
{
    u32 n;
    if (!plugged) return;
    if (rn < 4 && b != "FPU\2"[rn]) { rn = 0; if (b != 'F') return; }
    rx[rn++] = b;
    if (rn >= 8 && rn == (n = rx[6] | rx[7] << 8) + 12) { rn = 0; answer(rx[4], rx + 8); }
}
void hw_kick(void) {} void hw_uid(u8 *p) { memset(p, 7, 20); } void hw_update_on(void) {} void hw_fans_off(void) { fansoff++; } void hw_show(int b) { (void)b; }
void hw_run_app(void) { longjmp(out, X_RUN); }
void hw_leave(void) { longjmp(out, X_LEAVE); }

static int boot(void)          /* until the program runs, power goes, or it waits for the laptop for good */
{
    int r;
    for (;;) {
        now = rnd(); rn = 0;
        if ((r = setjmp(out)) == 0) upd_boot();
        if (r != X_LEAVE) return r;
    }
}
static void die(const char *w, u32 a, u32 b) { printf("FAIL: %s (cut %u, second %u)\n", w, a, b); exit(1); }
static int which(void) { return !memcmp(F + PAGE, oldapp, sizeof oldapp) ? 1 : !memcmp(F + PAGE, newapp, sizeof newapp) ? 2 : 0; }
static void check(u32 a, u32 b)
{
    if (memcmp(F, fixed0, PAGE) || memcmp(F + UPD_P * PAGE, fixedU, 3 * PAGE) || memcmp(F + 62 * PAGE, fixedD, 2 * PAGE)) die("page 0, updater, points or settings changed", a, b);
}
static void fresh_laptop(void) { plugged = 1; step = 0; next(); }

static void load(const char *name, u8 *to)
{
    FILE *f = fopen(name, "rb");
    if (!f || fread(to, 1, FLASH_SZ, f) != FLASH_SZ) { printf("can't read %s\n", name); exit(1); }
    fclose(f);
}

int main(int c, char **v)
{
    u32 part = c > 1 ? (u32)atoi(v[1]) : 0, parts = c > 2 ? (u32)atoi(v[2]) : 1, i, n, total, was[3] = {0}, second = 0; rec_t r;
    rs = 77;
    for (i = 0; i < FLASH_SZ; i++) F[i] = (u8)rnd();
    memset(F + STORE_P * PAGE, 0xFF, (UPD_P - STORE_P) * PAGE);
    memcpy(oldapp, F + PAGE, sizeof oldapp); memcpy(newapp, oldapp, sizeof newapp);
    for (i = 0; i < 9000; i++) newapp[rnd() % sizeof newapp] = (u8)rnd();
    memset(newapp + 20 * PAGE, 0xFF, 2 * PAGE);
    if (c > 4) {                                           /* two real step 4 images */
        load(v[4], start); memcpy(newapp, start + PAGE, sizeof newapp);
        load(v[3], F); memcpy(oldapp, F + PAGE, sizeof oldapp);
        if (memcmp(F, start, PAGE)) die("the two images have different first pages", 0, 0);
    }
    memset(&r, 0, sizeof r); r.magic = REC_MAGIC; r.seq = 1; r.app_crc = crc32(0, oldapp, sizeof oldapp); r.page0_crc = crc32(0, F, PAGE); r.crc = crc32(0, (u8 *)&r, sizeof r - 4);
    if (c > 4 && memcmp(F + REC_A * PAGE + 8, (u8 *)&r + 8, 8)) die("step 4's record doesn't match the image", 0, 0);
    if (c <= 4) memcpy(F + REC_A * PAGE, &r, sizeof r);
    memcpy(fixed0, F, PAGE); memcpy(fixedU, F + UPD_P * PAGE, 3 * PAGE); memcpy(fixedD, F + 62 * PAGE, 2 * PAGE); memcpy(start, F, FLASH_SZ);
    crcnew = crc32(0, newapp, sizeof newapp);
    /* one whole update, no trouble */
    fresh_laptop(); if (boot() != X_RUN || which() != 2) die("plain update", 0, 0);
    check(0, 0); total = ops;
    if (!part) printf("plain update: %u flash steps\n", total);
    rs = 1000 + part;
    for (n = 1 + part; n <= total; n += parts) {
        memcpy(F, start, FLASH_SZ);
        ops = 0; cut_at = n; fresh_laptop();
        if (boot() != X_CUT) die("no cut", n, 0);
        second = 0;
        for (i = 0; i < 3; i++) {                          /* power comes and goes during the recovery too */
            plugged = 0; ops = 0; cut_at = i < 2 ? 1 + rnd() % 15000 : 0; if (i < 2) second = cut_at;
            if (boot() == X_RUN) { if (!which()) die("ran a mixed program", n, second); if (i == 2) break; }
        }
        if (!which()) die("neither old nor new", n, second);
        check(n, second); was[which()]++;
        ops = 0; cut_at = 0;                               /* and it still takes an update */
        if (n % 16 == part % 16) { fresh_laptop(); if (boot() != X_RUN || which() != 2) die("update after recovery", n, second); check(n, second); }
    }
    printf("part %u: %u cuts: old program %u, new program %u, never anything else\n", part, was[1] + was[2], was[1], was[2]);
    /* damaged frames on the wire */
    for (i = 0; i < 40; i++) {
        memcpy(F, start, FLASH_SZ); ops = 0; cut_at = 0; corrupt = 4; nakd = 0; fresh_laptop();
        if (boot() != X_RUN || !which()) die("noise", i, 0);
        check(i, 0); was[0] += (u32)nakd;
    }
    corrupt = 0;
    /* wrong checksum for the whole build: refused, old program stays */
    memcpy(F, start, FLASH_SZ); badcrc = 1; fresh_laptop(); if (boot() != X_RUN || which() != 1 || last_st != E_STORE) die("bad file", 0, 0);
    printf("part %u: 40 noisy updates ok (%u frames sent again); bad file refused\n", part, was[0]);
    return 0;
}
