/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * J26 updater (DEV), logic. Rules it keeps:
 *   - The program (pages 1..28) is only written from the store, after the whole store has passed its
 *     CRC and a record saying so has been written. Until then the old program is intact and starts.
 *   - Once that record is there, any restart finishes the copy (store and record stay as they are).
 *   - The old record stays valid until the new one is complete (records A and B in turn).
 *   - A program that doesn't match its record is never started.
 *   - Only pages 1..58 can be erased or written: not page 0, not the updater, not points or settings. */
#include "upd.h"

static u8 buf[MAXPAY + 12];
static u32 unlocked;                   /* set only by a knock or an unfinished copy */
static u8 seq_no;

#define UNLOCK 0x5AFEC0DEu

u32 crc32(u32 c, const u8 *p, u32 n)
{
    static const u32 T[16] = {
        0x00000000, 0x1DB71064, 0x3B6E20C8, 0x26D930AC, 0x76DC4190, 0x6B6B51F4, 0x4DB26158, 0x5005713C,
        0xEDB88320, 0xF00F9344, 0xD6D6A3E8, 0xCB61B38C, 0x9B64C2B0, 0x86D3D2D4, 0xA00AE278, 0xBDBDF21C };
    c = ~c;
    while (n--) { c ^= *p++; c = (c >> 4) ^ T[c & 15]; c = (c >> 4) ^ T[c & 15]; }
    return ~c;
}

static u32 crc_pages(u32 first, u32 n)
{
    u32 c = 0;
    while (n--) { c = crc32(c, flash + first++ * PAGE, PAGE); hw_kick(); }
    return c;
}

static int same(const u8 *a, const u8 *b, u32 n)
{
    while (n--) if (*a++ != *b++) return 0;
    return 1;
}

/* the only place that writes flash */
static int write_page(u32 page, const u8 *src, u32 n)
{
    u32 i, v, off = page * PAGE;
    if (unlocked != UNLOCK || page < APP_P || page > REC_B || n > PAGE) return E_ARG;
    hw_kick();
    if (hw_erase(page)) return E_ERASE;
    for (i = 0; i < PAGE; i += 4) if (*(const u32 *)(const void *)(flash + off + i) != 0xFFFFFFFFu) return E_ERASE;
    for (i = 0; i < n; i += 4) {
        v = (u32)src[i] | (u32)src[i + 1] << 8 | (u32)src[i + 2] << 16 | (u32)src[i + 3] << 24;
        if (v != 0xFFFFFFFFu && hw_word(off + i, v)) return E_VERIFY;
    }
    return same(flash + off, src, n) ? E_OK : E_VERIFY;
}

static const rec_t *rec_at(u32 page)
{
    const rec_t *r = (const rec_t *)(const void *)(flash + page * PAGE);
    return r->magic == REC_MAGIC && crc32(0, (const u8 *)r, sizeof *r - 4) == r->crc ? r : 0;
}
static const rec_t *rec_now(void)
{
    const rec_t *a = rec_at(REC_A), *b = rec_at(REC_B);
    if (!a) return b;
    if (!b) return a;
    return (int32_t)(b->seq - a->seq) > 0 ? b : a;
}

static int write_rec(u32 app_crc, u32 page0_crc, const char *name)
{
    rec_t r; const rec_t *old = rec_now(); u32 i;
    u32 page = old == rec_at(REC_A) && old ? REC_B : REC_A;       /* never the one in force */
    r.magic = REC_MAGIC; r.seq = old ? old->seq + 1 : 1; r.app_crc = app_crc; r.page0_crc = page0_crc;
    for (i = 0; i < sizeof r.name; i++) r.name[i] = name[i];
    r.crc = crc32(0, (const u8 *)&r, sizeof r - 4);
    if (write_page(page, (const u8 *)&r, sizeof r)) return E_RECORD;
    return rec_now() == (const rec_t *)(const void *)(flash + page * PAGE) ? E_OK : E_RECORD;
}

static int app_ok(void)
{
    const rec_t *r = rec_now();
    return r && crc_pages(APP_P, APP_N) == r->app_crc;
}
static int store_ok(void)
{
    const rec_t *r = rec_now();
    return r && crc_pages(STORE_P, APP_N) == r->app_crc;
}

static void frame(u8 type, const u8 *p, u32 n)
{
    u8 h[8]; u32 c, i;
    h[0] = 'F'; h[1] = 'P'; h[2] = 'U'; h[3] = 2; h[4] = type; h[5] = seq_no; h[6] = (u8)n; h[7] = (u8)(n >> 8);
    c = crc32(crc32(0, h + 4, 4), p, n);
    for (i = 0; i < 8; i++) hw_put(h[i]);
    for (i = 0; i < n; i++) hw_put(p[i]);
    for (i = 0; i < 4; i++) hw_put((u8)(c >> (8 * i)));
}

static void copied(u32 done) { u8 d = (u8)done; frame('p', &d, 1); }

/* store -> program. all = also rewrite pages that already look right (after an interrupted copy) */
static int copy_store(int all)
{
    u32 i, k;
    for (i = 0; i < APP_N; i++) {
        const u8 *s = flash + (STORE_P + i) * PAGE;
        if (all || !same(flash + (APP_P + i) * PAGE, s, PAGE)) {
            for (k = 0; k < 3 && write_page(APP_P + i, s, PAGE); k++) ;
            if (k == 3) return E_COPY;
        }
        copied(i + 1);
    }
    return app_ok() ? E_OK : E_COPY;
}

/* waits up to ms for a whole valid frame to the dryer. Returns its type, or 0. Payload in buf + 8. */
static u8 get_frame(u32 ms, u32 *len)
{
    u32 n = 0, need = 12, t0 = hw_ms(), tb = t0, c;
    int b;
    while (n ? hw_ms() - tb < 250u : hw_ms() - t0 < ms) {
        hw_kick();
        if (hw_ms() - t0 > ms + 1500u) return 0;               /* endless noise can't hold the dryer here */
        if ((b = hw_get()) < 0) continue;
        tb = hw_ms();
        if (n < 4) {
            if ((u8)b != "FPU\1"[n]) { n = 0; if (b != 'F') continue; }
        }
        buf[n++] = (u8)b;
        if (n == 8) {
            *len = (u32)buf[6] | (u32)buf[7] << 8;
            if (*len > MAXPAY) { n = 0; continue; }
            need = 12 + *len;
        }
        if (n >= 8 && n == need) {
            c = crc32(0, buf + 4, 4 + *len);
            n = 0;
            if (c == ((u32)buf[need - 4] | (u32)buf[need - 3] << 8 | (u32)buf[need - 2] << 16 | (u32)buf[need - 1] << 24)) {
                seq_no = buf[5];
                return buf[4];
            }
            frame('n', buf, 0);                                /* damaged: ask again */
        }
    }
    return 0;
}

static int knock(u8 type, u32 len) { return type == 'K' && len == KNOCK_LEN && same(buf + 8, (const u8 *)KNOCK, KNOCK_LEN); }

static void put32(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }
static u32 get32(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }

/* 'i': version, flags (1 program ok, 2 store matches the record), app pages, page size, UID block, page 0 crc,
 * updater crc, record (seq, app crc, name) */
static void send_info(void)
{
    u8 d[84]; u32 i; const rec_t *r = rec_now();
    for (i = 0; i < sizeof d; i++) d[i] = 0;
    d[0] = UPD_VERSION; d[1] = (u8)((app_ok() ? 1 : 0) | (store_ok() ? 2 : 0)); d[2] = APP_N; d[3] = PAGE / 1024;
    hw_uid(d + 4);
    put32(d + 24, crc_pages(0, 1)); put32(d + 28, crc_pages(UPD_P, 3));
    if (r) { put32(d + 32, r->seq); put32(d + 36, r->app_crc); for (i = 0; i < 32; i++) d[40 + i] = (u8)r->name[i]; }
    put32(d + 72, crc_pages(STORE_P, APP_N));
    frame('i', d, 76);
}

static int commit(u32 app_crc, u32 page0_crc, const u8 *name)
{
    char nm[32]; u32 i; int e;
    for (i = 0; i < 32; i++) nm[i] = (char)name[i];
    if (crc_pages(0, 1) != page0_crc) return E_BASE;
    if (crc_pages(STORE_P, APP_N) != app_crc) return E_STORE;
    if (*(const u32 *)(const void *)(flash + STORE_P * PAGE) == 0xFFFFFFFFu) return E_BLANK;
    if ((e = write_rec(app_crc, page0_crc, nm))) return e;
    return copy_store(0);
}

/* heaters are off from the first instruction after a restart until the program starts again */
static void update_mode(void)
{
    u32 len = 0, t0, fans = 1, a, n; u8 t, st, d[20]; int bad = !app_ok();
    unlocked = UNLOCK;
    hw_update_on(); hw_show(bad);
    send_info();
    t0 = hw_ms();
    u32 on = t0;
    for (;;) {
        t = get_frame(1000, &len);
        if (fans && hw_ms() - on > 180000u) { hw_fans_off(); fans = 0; }
        if (!t) {
            if (hw_ms() - t0 < 60000u) continue;
            if (app_ok()) return;                              /* laptop gone: back to the program */
            seq_no = 0; send_info(); t0 = hw_ms();             /* no good program: wait for the laptop */
            continue;
        }
        t0 = hw_ms(); st = E_ARG;
        const u8 *p = buf + 8;
        if (t == 'K') { if (knock(t, len)) send_info(); continue; }
        if (t == 'R' && len == 8) {
            a = get32(p); n = get32(p + 4);
            if (a == 0x1FFFF7E0u && n == 20) { hw_uid(d); frame('r', d, 20); continue; }
            if (a < FLASH_SZ && n && n <= 1024 && a + n <= FLASH_SZ) { frame('r', flash + a, n); continue; }
        } else if (t == 'W' && len == PAGE + 4 && get32(p) < APP_N) {
            st = (u8)write_page(STORE_P + get32(p), p + 4, PAGE);
        } else if (t == 'C' && len == 40) {
            st = (u8)commit(get32(p), get32(p + 4), p + 8);
            bad = !app_ok(); hw_show(bad);
        } else if (t == 'G' && len == 0) {
            if (app_ok()) { frame('a', (const u8 *)"\0", 1); return; }
            st = E_NOAPP;
        }
        frame('a', &st, 1);
    }
}

static void say(const char *s) { while (*s) hw_put((u8)*s++); }

/* every restart comes here first */
void upd_boot(void)
{
    u32 len = 0, t0; const rec_t *r; int ok;
    unlocked = 0; seq_no = 0;
    ok = app_ok();
    say(ok ? "\r\n$FPU,1,start\r\n" : store_ok() ? "\r\n$FPU,1,finishing update\r\n" : "\r\n$FPU,1,no valid program\r\n");
    for (t0 = hw_ms(); hw_ms() - t0 < 400u; )                  /* the laptop can always get in here */
    {
        u8 t = get_frame(50, &len);
        if (knock(t, len)) { update_mode(); hw_leave(); }
    }
    if (!ok && store_ok()) {                                   /* power went during the copy: finish it */
        unlocked = UNLOCK;
        hw_update_on(); hw_show(0);
        r = rec_now();
        /* a record written while the power went could be weakly programmed: write it again, to the other page */
        if (r) write_rec(r->app_crc, r->page0_crc, r->name);
        if (copy_store(1) == E_OK) hw_leave();
        ok = app_ok();
    }
    if (ok) hw_run_app();
    update_mode();
    hw_leave();
}
