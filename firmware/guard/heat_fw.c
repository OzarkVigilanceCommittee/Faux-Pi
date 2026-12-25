/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Heater watch and heater test, dryer side (DEV). Part of the safety stops: guard_fw.c includes this file.
 * See guard_build.py for what they do. The way a cutout is recognized (power on, heater sensor falling, air not)
 * follows X4L: Dry Harder, MIT license, see THIRD-PARTY NOTICES.txt. */
#include "heat.h"
#ifdef GUARD_HOST
#define PART1
#define PART2
#else
#define PART1 __attribute__((noinline, section(".part1")))     /* 0x08009000 */
#define PART2 __attribute__((noinline, section(".part2")))     /* 0x0800E000 */
#endif

#define CHFLAG    ((volatile uint8_t *)0x200004AEu)
#define IDLECNT   (*(volatile uint32_t *)0x20000010u)
#define UP_HELD   (*(volatile uint8_t *)0x20000555u)
#define DOWN_HELD (*(volatile uint8_t *)0x20000556u)
#define CAL       ((volatile uint8_t *)0x20001800u)     /* on-screen calibration and the Faux Pi menu (oscal_build.py) */
#define CAL_MAGIC 0xCA1B0001u
enum { CAL_STATE = 4, CAL_SETS = 5, CAL_LOCK = 0x10, CAL_TIMER = 8, CAL_AO = 0x3C, CAL_ITEM = 0x3E, CAL_ARMED = 2 };
#define ANN       ((volatile uint8_t *)0x20001A00u)     /* annealing: +0 setup open, +0x20 + 0x20 * chamber: stage (5 = done) */
#define READING(ch) (*(volatile int32_t *)(RD_PTR[ch] + 0x60u))     /* calibrated, C x10; the setting is this + 2 C */
#define POINTS_FL 0x0801F000u

#define CUT_FALL  50                /* a cutout: heater down 5 C (more if less power explains it) ... */
#define CUT_FULL  25                /* (2.5 C when it was near full heat all along: some heaters switch off and on quickly) */
#define CUT_BACK  12                /* ... from its highest of the last 24 s ... */
#define CUT_ON    10                /* ... looking at 20 s or more ... */
#define CUT_OFF   30                /* ... with the power never off in the last 60 s (after a fan stop the heater needs that long) ... */
#define CUT_Q     30                /* ... that is 15 % or more ... */
#define CUT_AIR   20                /* ... and the air not more than 2 C down (an open lid) */
#define CUT_LEAD  2                 /* nor, over 96 s, more than twice what the heater is down: after a lid or cold spools the air leads */
#define CUT_BELOW 5.0f              /* new limit: this far under the reading at which it cut out */
#define CUT_AGAIN 300000u           /* after a cutout it looks again once the heater is 2 C up from its lowest, or after 5 minutes */
#define CUT_UP    20
#define EVEN      64                /* of 256: how much of a power cut an even heater shows within those 24 s */
#define FULL_Q    109               /* from 55 % power up a heater like the developer's gives 90 % of its full heat or more */
#define PRACTICE  400u              /* practice cutout: heat off for 40 s */

#define TEST_S    9000u             /* the test ends by itself after 2.5 hours at most */
#define TEST_HOLD 1200000u          /* passed: at temperature this long without a cutout */
#define TEST_COOL 500               /* only from a chamber under 50 C */
#define STILL_MS  600000u           /* heater reading within 0.2 C for this long although it heats (longest in the developer's logs: 126 s): */
#define STILL_OFF 300u              /* heat off for up to 30 s, the reading has to fall ... */
#define STILL_END 45000u            /* ... else the heater sensor is stuck */
enum { EV_CUTOUT = 11, EV_OWN = 12, EV_TEST = 13, EV_TESTEND = 14, EV_HOLDS = 15, EV_NOSAVE = 16 };
enum { TE_PASS = 1, TE_LESS = 2, TE_STOPPED = 3, TE_TIME = 4, TE_SAFETY = 5, TE_OTHER = 6 };

/* ---- the record in flash ---- */
#ifdef GUARD_HOST
int flash_left = 1 << 30;           /* tests: the power goes after this many writes */
static uint32_t fl_crc(const void *p, uint32_t n)
{
    uint32_t c = 0xFFFFFFFFu;
    for (uint32_t i = 0; i < n; i++) { c ^= (uint32_t)((const uint8_t *)p)[i] << 24; for (int k = 0; k < 8; k++) c = c & 0x80000000u ? c << 1 ^ 0x04C11DB7u : c << 1; }
    return c;
}
float host_own(int ch) { return own_limit(ch); }
static void fl_open(void) {}
static void fl_close(void) {}
static int fl_erase(uint32_t a) { if (flash_left-- <= 0) return 1; for (int i = 0; i < 512; i++) ((uint32_t *)(uintptr_t)a)[i] = 0xFFFFFFFFu; return 0; }
static int fl_word(uint32_t a, uint32_t v) { uint32_t *p = (uint32_t *)(uintptr_t)a; if (flash_left-- <= 0 || *p != 0xFFFFFFFFu) return 1; *p = v; return 0; }
#else
#define fl_crc ((uint32_t (*)(const void *, uint32_t))0x080039A5u)      /* the factory's own routines, as the calibration uses them */
#define fl_erase ((int (*)(uint32_t))0x08003DD5u)
#define fl_word ((int (*)(uint32_t, uint32_t))0x08003EA9u)
static void fl_open(void) { __asm__ volatile("cpsid i"); ((void (*)(void))0x08003E6Du)(); ((void (*)(uint32_t))0x08003D91u)(0x1307u); }
static void fl_close(void) { ((void (*)(void))0x08003DADu)(); __asm__ volatile("cpsie i"); }
#endif
#define SLOT(i) ((const volatile uint32_t *)(uintptr_t)(HEAT_FL + 16u * (uint32_t)(i)))

static int blank(int i) { const volatile uint32_t *p = SLOT(i); return (p[0] & p[1] & p[2] & p[3]) == 0xFFFFFFFFu; }
static int same(int i)
{
    const volatile uint32_t *p = SLOT(i), *s = (const volatile uint32_t *)&HT->saved;
    return p[0] == s[0] && p[1] == s[1] && p[2] == s[2] && p[3] == s[3];
}

PART1 static void heat_load(void)           /* at power-up: the last valid record, else nothing learned */
{
    volatile heat_t *h = HT;
    volatile uint32_t *s = (volatile uint32_t *)&h->saved;
    int i, ch;
    h->slot = -1;
    for (i = HEAT_SLOTS - 1; i >= 0; i--) {
        const volatile uint32_t *p = SLOT(i);
        const volatile heat_rec *r = (const volatile heat_rec *)p;
        if (p[0] != HEAT_MAGIC || fl_crc((const void *)p, 12u) != p[3]) continue;
        for (ch = 0; ch < 2; ch++) if (r->lim[ch][0] < OWN_MIN || r->lim[ch][1] < r->lim[ch][0] || r->lim[ch][1] > OWN_TOP || r->done[ch] > 2u) break;
        if (ch < 2) continue;
        s[0] = p[0]; s[1] = p[1]; s[2] = p[2]; s[3] = p[3];
        h->slot = (int16_t)i; h->have = 1u;
        break;
    }
    for (ch = 0; ch < 2; ch++) {
        if (!h->have) { h->saved.lim[ch][0] = OWN_TOP; h->saved.lim[ch][1] = OWN_TOP; }
        h->c[ch].a = h->saved.lim[ch][0]; h->c[ch].b = h->saved.lim[ch][1];
    }
}

/* keeps flash equal to h->saved. Normally the next free slot, so nothing is erased and a power cut costs nothing.
 * Also puts the record back after a calibration save has erased the page. */
PART1 static void heat_keep(void)
{
    volatile heat_t *h = HT;
    volatile uint32_t *s = (volatile uint32_t *)&h->saved;
    int i, bad = 0;
    if (!h->have || h->fails >= 3u || (h->slot >= 0 && same(h->slot))) return;
    h->saved.magic = HEAT_MAGIC;
    h->saved.crc = fl_crc((const void *)s, 12u);
    for (i = HEAT_SLOTS; i > 0 && blank(i - 1); i--) {}
    fl_open();
    if (i >= HEAT_SLOTS) {                  /* full: start the page again, with the calibration points */
        uint32_t any = 0xFFFFFFFFu;
        for (i = 0; i < 52; i++) { h->pts[i] = ((const volatile uint32_t *)(uintptr_t)POINTS_FL)[i]; any &= h->pts[i]; }
        bad = fl_erase(POINTS_FL);
        for (i = 0; i < 52 && !bad && any != 0xFFFFFFFFu; i++) if (h->pts[i] != 0xFFFFFFFFu) bad = fl_word(POINTS_FL + 4u * (uint32_t)i, h->pts[i]);
        i = 0;
    }
    for (int k = 0; k < 4 && !bad; k++) bad = fl_word(HEAT_FL + 16u * (uint32_t)i + 4u * (uint32_t)k, s[k]);
    fl_close();
    h->slot = (int16_t)i;
    if (!bad && same(i)) h->fails = 0u;
    else if (++h->fails >= 3u) tell(0, EV_NOSAVE, 0);
}

/* ---- the watch ---- */
static uint8_t least(uint8_t a, uint8_t b) { return a < b ? a : b; }

PART1 static void lower(int ch, float peak, float qp, int own_control)      /* the heater cut out at peak, at that share of full heat */
{
    volatile heat_t *h = HT;
    volatile heat_ch *c = &h->c[ch];
    float a = (float)c->a, b = (float)c->b, w = (qp - 0.4f) * 2.0f, lim = peak - CUT_BELOW, was;
    int testing = h->st == HT_RUN && h->ch == ch;
    if (!(w > 0.0f)) w = 0.0f;
    if (w > 1.0f) w = 1.0f;
    was = b + (a - b) * w;
    if (was < lim) { if (!own_control) return; lim = was - 2.0f; }      /* fixed power and limit tests go over the limit on purpose */
    if (lim < (float)OWN_MIN) lim = (float)OWN_MIN;
    if (w >= 0.5f) {
        if (lim < a) a = lim;
        if (w < 1.0f && b + (a - b) * w > lim) b = (lim - a * w) / (1.0f - w);
        if (b < a) b = a;
    } else {
        if (lim < b) b = lim;
        if (a > b) a = b;
    }
    uint8_t na = (uint8_t)a, nb = (uint8_t)b;
    if (na < OWN_MIN) na = OWN_MIN;
    if (nb < na) nb = na;
    if (na == c->a && nb == c->b) return;
    c->a = na; c->b = nb;
    h->saved.lim[ch][0] = testing ? least(na, h->old_a) : na;
    h->saved.lim[ch][1] = testing ? least(nb, h->old_b) : nb;
    h->saved.done[ch] = 0u; h->saved.hold[ch] = 0u;
    h->have = 1u; h->fails = 0u;                                /* saved right away: a power cut loses nothing */
    tell(ch, EV_OWN, na * 1000 + nb);
}

/* Power eased off from top to low (0 to 200): how much more the heater may cool, in 256ths of its heat over the air.
 * By the heat curve or, for a heater that follows the power evenly, by the power. 3 % is just the control's own small steps. */
PART2 static int eased(int top, int low)
{
    int ht = (int)heat800((uint32_t)top * 4u), less = (ht - (int)heat800((uint32_t)low * 4u)) * 256 / ht, even = (top - low) * EVEN / top;
    if (low >= FULL_Q || less < even) less = even;
    return less > 8 ? less - 8 : 0;
}

PART2 static float share(uint32_t duty) { return (float)heat800(duty) * 0.00125f; }      /* of full heat, 0 to 1 */

PART1 static void watch(int ch, uint32_t duty, int32_t air, int own_control)     /* every 2 s, chamber running */
{
    volatile heat_ch *c = &HT->c[ch];
    int i, n = c->n, p, sum = 0, m = 0, top = 1, low = 200;
    if (n == HW_N) {
        for (i = 0; i < HW_N - 1; i++) { c->tn[i] = c->tn[i + 1]; c->air[i] = c->air[i + 1]; c->q[i] = c->q[i + 1]; }
        n--;
    }
    c->tn[n] = NTC[ch]; c->air[n] = (int16_t)air; c->q[n] = (uint8_t)(duty / 4u); c->n = (uint8_t)(n + 1);
    c->qs += (share(duty) - c->qs) * 0.2f;
    uint32_t now = MS;
    if (c->low) {
        if (c->tn[n] < c->low) c->low = c->tn[n];
        if (c->tn[n] >= c->low + CUT_UP || now - c->found_at >= CUT_AGAIN) c->low = 0;
        c->n = 0u;
        return;
    }
    if (n < CUT_ON) return;
    for (i = n > CUT_OFF ? n - CUT_OFF : 0; i <= n; i++) if (c->q[i] < CUT_Q || c->tn[i] == -32768) return;
    for (p = n, i = n - 1; i >= 0 && i >= n - CUT_BACK; i--) if (c->tn[i] > c->tn[p]) p = i;
    int fall = c->tn[p] - c->tn[n];
    if (c->air[p] - c->air[n] > CUT_AIR) return;
    for (i = 0; i < n; i++) if (c->air[i] - c->air[n] > CUT_LEAD * fall) return;
    for (i = p; i >= 0 && i >= p - 30; i--) if (c->q[i] > top) top = c->q[i];
    for (i = n; i >= p || i >= n - CUT_ON; i--) if (c->q[i] < low) low = c->q[i];
    if ((fall - (low >= FULL_Q ? CUT_FULL : CUT_FALL)) * 256 < (c->tn[p] - c->air[p]) * eased(top, low)) return;
    c->found_at = HT->cut_at = now; c->low = NTC[ch];
    for (i = p; i >= 0 && i > p - 12; i--) { sum += c->q[i]; m++; }
    float peak = (float)c->tn[p] * 0.1f;
    c->n = 0u;
    if (c->cuts < 255u) c->cuts++;
    tell(ch, EV_CUTOUT, c->tn[p]);
    lower(ch, peak, share((uint32_t)(sum * 4 / m)), own_control);
}

/* ---- the heater test ---- */
static int idle(int ch)                     /* may a test start on this chamber? */
{
    return !TGT[0] && !TGT[1] && !GD->c[0].stop && !GD->c[1].stop && !FAULTS && SCREEN == 6u
        && !ANN[0] && (ANN[0x20 + 0x20 * ch] == 0u || ANN[0x20 + 0x20 * ch] == 5u);
}

PART2 static int test_start(int ch)
{
    volatile heat_t *h = HT;
    h->ch = (uint8_t)ch; h->t0 = h->tkey = h->tmin = h->still_at = MS;
    if (!(READING(ch) < TEST_COOL)) { h->st = HT_WARM; return 17; }
    h->st = HT_RUN; h->word = 0u; h->probe = 0u; h->nmin = 0u; h->near_at = 0u;
    h->old_a = h->c[ch].a; h->old_b = h->c[ch].b;
    h->c[ch].a = h->c[ch].b = OWN_TOP; h->c[ch].cuts = 0u;      /* found anew; the saved limits stay until something replaces them */
    h->lo = h->hi = NTC[ch];
    if (*(volatile uint32_t *)CAL == CAL_MAGIC) CAL[CAL_AO + ch] = 0u;      /* Always On off */
    ANN[0x20 + 0x20 * ch] = 0u;
    CHFLAG[ch] = 1u; IDLECNT = 0u; CNT[ch] = TEST_S;            /* the dryer's own timer also ends it */
    TGT[ch] = TOP;                                              /* the saved setting isn't touched */
    post_target(0x81u, POST_BLK);
    tell(ch, EV_TEST, TOP);
    return 0;
}

static void test_over(int why)
{
    volatile heat_t *h = HT;
    int ch = h->ch;
    volatile heat_ch *c = &h->c[ch];
    h->st = HT_OFF;
    if (why <= TE_LESS) {
        h->saved.lim[ch][0] = c->a; h->saved.lim[ch][1] = c->b;
        h->saved.done[ch] = (uint8_t)why; h->saved.hold[ch] = h->held;
        h->have = 1u; h->fails = 0u;
    } else {                                /* not finished: whatever is lower, the old limits or what it found so far */
        c->a = least(c->a, h->old_a); c->b = least(c->b, h->old_b);
    }
    if (TGT[ch]) chamber_off(ch);
    if (why != TE_STOPPED && why != TE_SAFETY) { h->st = HT_RESULT; h->word = (uint8_t)why; }
    tell(ch, EV_TESTEND, why);
    if (why <= TE_LESS) tell(ch, EV_HOLDS, h->held);
}

PART2 static void test_sample(int ch, uint32_t now, uint32_t duty)     /* every 2 s */
{
    volatile heat_t *h = HT;
    int32_t air = READING(ch), top = TOP * 10, sum = 0;
    int i, flat, near = air >= top - 30, tn = NTC[ch];
    if (now - h->tmin >= 60000u) {
        h->tmin = now;
        if (h->nmin == 16u) for (i = 0; i < 15; i++) h->mins[i] = h->mins[i + 1]; else h->nmin++;
        h->mins[h->nmin - 1] = (int16_t)air;
    }
    flat = now - h->t0 > 1800000u && h->nmin == 16u && air - h->mins[0] < 8 && h->mins[0] - air < 8;
    if (!near && !flat) h->near_at = 0u;
    else if (!h->near_at) h->near_at = now;
    if (h->near_at && now - h->near_at >= TEST_HOLD && (!h->c[ch].cuts || now - h->cut_at >= TEST_HOLD)) {
        for (i = 0; i < h->nmin; i++) sum += h->mins[i];
        sum = (sum / h->nmin + 25) / 10;
        h->held = sum > TOP ? TOP : (uint8_t)sum;
        test_over(near ? TE_PASS : TE_LESS);
        return;
    }
    if (tn < h->lo) h->lo = (int16_t)tn;
    if (tn > h->hi) h->hi = (int16_t)tn;
    if (h->hi - h->lo > 2 || duty < 120u) {
        h->lo = h->hi = (int16_t)tn; h->still_at = now;
        if (h->probe) { h->probe = 0u; h->c[ch].off = 0u; h->c[ch].low = (int16_t)tn; h->c[ch].found_at = now; }      /* not a cutout */
    }
    if (now - h->still_at >= STILL_MS) {
        if (!h->probe) { h->probe = 1u; h->c[ch].off = STILL_OFF; }
        else if (now - h->still_at >= STILL_MS + STILL_END) stop(ch, STOP_SENSOR);
    }
    if (h->probe) h->c[ch].n = 0u;
}

PART2 static void test_keys(uint32_t now)   /* every 100 ms, before the dryer's own key handling */
{
    volatile heat_t *h = HT;
    int ch = SELECTED ? 1 : 0;
    uint8_t k = KEYS & 15u;
    if (h->st == HT_RUN) {
        ch = h->ch;
        AUTOCNT[0] = 0u; AUTOCNT[1] = 0u;                       /* AUTO doesn't start the other chamber meanwhile */
        if (GD->c[ch].stop || FAULTS) test_over(TE_SAFETY);
        else if (!TGT[ch]) test_over(now - h->t0 >= TEST_S * 1000u - 10000u ? TE_TIME : TE_STOPPED);
        else if (TGT[1 - ch]) test_over(TE_OTHER);
        else if (now - h->t0 >= TEST_S * 1000u + 5000u) test_over(TE_TIME);
        else if (k || TGT[ch] != TOP || SCREEN != 6u) { if (k) KEYS = 0u; test_over(TE_STOPPED); }       /* any key ends it */
        return;
    }
    if (h->st == HT_RESULT) {
        if (TGT[h->ch] || GD->c[h->ch].stop) h->st = HT_OFF;
        else if (k && ch == h->ch && SCREEN == 6u) { KEYS = 0u; h->st = HT_OFF; }        /* this press only clears it */
        return;
    }
    if (h->st == HT_WARM) { if (now - h->t0 >= 4000u || k) h->st = HT_OFF; return; }
    if (*(volatile uint32_t *)CAL != CAL_MAGIC) return;         /* plain build: no Faux Pi menu */
    if (h->st == HT_MENU) {                                     /* "tESt" blinks: SET twice starts it */
        if (ch != h->ch || !idle(ch) || (UP_HELD && DOWN_HELD) || now - h->tkey >= 5000u) h->st = HT_OFF;
        else if (k) {
            KEYS = 0u; IDLECNT = 0u; h->tkey = now;
            if (k & 1u) h->st = HT_OFF;
            else if (k & 6u) {                                  /* UP: on to CAL. DOWN: back to AnnEAL */
                h->st = HT_OFF;
                CAL[CAL_STATE] = CAL_ARMED; CAL[CAL_LOCK] = 1u; CAL[CAL_ITEM] = (k & 2u) ? 0u : 1u; CAL[CAL_SETS] = 0u;
                *(volatile uint16_t *)(CAL + CAL_TIMER) = 0u;
            } else if (++h->sets >= 2u) test_start(ch);
        }
    } else if (CAL[CAL_STATE] == CAL_ARMED && !CAL[CAL_LOCK] && (CAL[CAL_ITEM] ? k & 2u : k & 4u) && !(k & 9u) && idle(ch)) {
        KEYS = 0u; IDLECNT = 0u; CAL[CAL_STATE] = 0u; CAL[CAL_ITEM] = 0u;
        if (ANN[0x20 + 0x20 * ch] == 5u) ANN[0x20 + 0x20 * ch] = 0u;    /* "donE" of an annealing run: gone with any key */
        h->st = HT_MENU; h->ch = (uint8_t)ch; h->sets = 0u; h->tkey = now;
    }
}

/* J26 command H (fixed entry point): 0 ask, 1 start the test, 2 stop it, 3 practice cutout, 4 forget the limits,
 * 5 practice fault: an E3 on this chamber, until the dryer is unplugged or restarted. Returns the answer code. */
PART2 __attribute__((used)) int heat_cmd(int ch, uint32_t what, uint32_t confirm)
{
    volatile heat_t *h = HT;
    volatile heat_ch *c = &h->c[ch];
    int code = 0;
    if (what > 5u) code = 3;
    else if ((what == 1u || what >= 4u) && confirm != 4321u) code = 13;
    else if (what == 1u) {
        if (FAULTS) code = 7;
        else if (GD->c[0].stop || GD->c[1].stop) code = 15;
        else if (TGT[0] || TGT[1]) code = 5;
        else if (!idle(ch) || (*(volatile uint32_t *)CAL == CAL_MAGIC && CAL[CAL_STATE])) code = 8;
        else code = test_start(ch);
    } else if (what == 2u) { if (h->st == HT_RUN && h->ch == ch) test_over(TE_STOPPED); else code = 6; }
    else if (what == 3u) { if (TGT[ch]) c->off = PRACTICE; else code = 6; }
    else if (what == 5u) FAULTS |= (uint16_t)(0x10u << ch);
    else if (what == 4u) {
        if (h->st == HT_RUN) code = 5;
        else {
            c->a = c->b = h->saved.lim[ch][0] = h->saved.lim[ch][1] = OWN_TOP; h->saved.done[ch] = 0u; h->saved.hold[ch] = 0u;
            if (h->slot >= 0) h->have = 1u;
            h->fails = 0u; tell(ch, EV_OWN, OWN_TOP * 1000 + OWN_TOP);
        }
    }
    h->ans[0] = c->a; h->ans[1] = c->b; h->ans[2] = h->saved.done[ch]; h->ans[3] = h->saved.hold[ch];
    h->ans[4] = h->st == HT_RUN && h->ch == ch; h->ans[5] = c->cuts;
    return code;
}

/* a80 b40 c20 d10 f08 g04 e02 */
static const uint8_t TWORDS[6][6] = {
    {0x1E, 0x9E, 0xBC, 0x1E, 0x00, 0x00},       /* tESt */
    {0xCE, 0xEE, 0xBC, 0xBC, 0x00, 0x00},       /* PASS */
    {0x6E, 0x36, 0x1A, 0x76, 0x00, 0x00},       /* HoLd + the two digits it holds */
    {0x9A, 0x36, 0x36, 0x1A, 0x00, 0x00},       /* CooL  chamber still too warm to start */
    {0x26, 0x36, 0x00, 0x9E, 0x26, 0x76},       /* no End  the time was up, or the other chamber was started */
    {0, 0, 0, 0, 0, 0},
};

static int test_word(int ch, uint8_t *w)          /* what the name area shows for this chamber, 0 = nothing of ours */
{
    volatile heat_t *h = HT;
    const volatile uint8_t *font = (const volatile uint8_t *)0x080069C4u;
    int i, k;
    if (h->st == HT_OFF || h->ch != ch) return 0;
    if (h->st == HT_WARM) k = 3;
    else if (h->st == HT_RESULT) k = h->word == TE_PASS ? 1 : h->word == TE_LESS ? 2 : 4;
    else k = (h->st == HT_MENU ? (MS & 511u) >= 256u : (MS & 2047u) >= 1536u) ? 5 : 0;
    for (i = 0; i < 6; i++) w[i] = TWORDS[k][i];
    if (k == 2) { w[4] = font[h->held / 10u % 10u]; w[5] = font[h->held % 10u]; }
    return 1;
}
