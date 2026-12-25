/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Convection Cooking 3: heater power without on/off swings (DEV). The same file is built for the
 * dryer (arm-none-eabi-gcc) and for the PC (test reference), so both give the same answer.
 * (Folder and function names stay cc2: same hooks, same place in flash and RAM as Convection Cooking 2.)
 *
 * What was wrong before: Convection Cooking 2 assumed that 40 % power gives 40 % of the heat. On the real
 * dryer (7 logged runs, 2026-12-19 to 12-21, both chambers) the heater gives almost no heat under
 * about 15 % and nearly all of it from about 45 % up. So the model pushed too hard in between, and its
 * two on/off rules (coast, element limit) turned that into swings between 0 and 40-100 %.
 *
 * Every 2 s (when the factory would run its PID) this does:
 *  1. Air loop:    how warm should the heater be? Reading + K_AIR x (degrees missing) + learned need.
 *                  Never above the element limit: target + 30 C, with +0.5 C more per C of target
 *                  above 68 C, at most +40, never above 130 C (factory cutoff 140).
 *  2. Heater loop: how much heat keeps the heater NTC there? Steady part + correction + slow trim,
 *                  less while the heater is already rising.
 *  3. Heat curve:  the power setting that really gives that much heat (measured, see UH/QH).
 * Near the limit and near the target the power eases down. It goes to 0 only when the reading is more
 * than CC_OVER above the target, or as a safety net when the heater NTC passes the cut.
 *     own: this dryer's own heater limit, learned when a heater switched itself off (firmware/guard/heat_fw.c); 130 = none.
 *     lim: heater limit test (J26 /elemlimit, 130 to 136 C): replaces the limit for that run; 0 = none.
 */
#include <stdint.h>

#ifndef CC2_CAP_LOW
#define CC2_CAP_LOW 30.0f     /* element limit above the target under 68 C (factory warm-up: 30; factory PID: 20) */
#endif
#ifndef CC2_CAP_HI_K
#define CC2_CAP_HI_K 0.5f     /* extra element headroom per C of target above 68 C (0 = +30 at every setting) */
#endif
#define CC2_CAP_HI_MAX 40.0f  /* most headroom above the target */
#define CC2_CAP_MAX 130.0f    /* element limit never above this (factory element cutoff 140 C) */
#define CC_CUT 15.0f          /* safety net: power off this far over the element limit ... */
#define CC_CUT_MAX 135.0f     /* ... and always from here; the heat already fades out over the last ... */
#define CC_OWNCUT 5.0f        /* with a limit of its own the dryer is off this far over it */
#define CC_FADE 4.0f          /* ... C before it */
#define CC_LIMCUT 3.0f        /* the same in a heater limit test ... */
#define CC_LIMCUT_MAX 136.5f  /* ... (the safety stop ends the test at 137) */
#define CC_OVER 1.0f          /* reading this far over the target: power may go to 0 */
#define CC_LOW 0.06f          /* up to the target at least this trickle (about 3 % of the heat) */

#ifndef CC_TUNED              /* chosen on plants fitted to the 7 real runs (firmware/cc2/fit, plant.FittedChamber) */
#define K_AIR 5.0f            /* heater C per C of air missing */
#define TI_AIR 80.0f          /* s, how fast the need is learned */
#define E_MAX 1.0f            /* C, largest error the need learns from */
#define NEED0 0.20f           /* first guess of the need: C of heater per C of target above 20 */
#define K_HEAT 0.010f         /* heat (0..1) per C the heater is off its aim */
#define TI_HEAT 50.0f         /* s */
#define TD_HEAT 15.0f         /* s, braking while the heater rises */
#define FF_HEAT 0.015f        /* steady heat per C of heater above the air */
#define I_MAX 0.20f           /* most the slow trim adds */
#endif
#ifndef I_MIN
#define I_MIN -0.70f          /* most it takes away (a much stronger heater) */
#endif
#define CC_SWING 0.15f        /* power falls this much and climbs back this much = one swing ... */
#ifndef CC_SOFTER
#define CC_SOFTER 0.70f       /* ... then both loops get this much gentler ... */
#endif
#define CC_SOFT_MIN 0.3f      /* ... down to this, until the next start */
#define CC_DT 2.0f            /* s between calls */

#define NCURVE 8
static const float CC_UH[NCURVE] = {0.0f, 0.10f, 0.20f, 0.25f, 0.30f, 0.37f, 0.45f, 1.0f};   /* power setting */
static const float CC_QH[NCURVE] = {0.0f, 0.05f, 0.14f, 0.28f, 0.48f, 0.70f, 0.88f, 1.0f};   /* share of full heat */

typedef struct {
    float aim;         /*  0 heater temperature wanted (C) */
    float need;        /*  4 learned: heater C above the target that holds the target */
    float ts;          /*  8 reading used (C) */
    float tn;          /* 12 heater NTC used (C) */
    float trim;        /* 16 slow trim of the heater loop (share of full heat) */
    float u;           /* 20 power 0..1 */
    float cap;         /* 24 element limit in force (C) */
    uint32_t last;     /* 28 ms of last call */
    uint32_t mine;     /* 32 duty this routine set (0..800) */
    uint8_t mode;      /* 36 1 start, 2 normal, 3 reading over target, 4 at the element limit, 5 element cut */
    uint8_t tr;        /* 37 target at the last call */
    uint8_t dir;       /* 38 swing check: 0 watching for a fall, 1 watching for a climb back */
    uint8_t swings;    /* 39 swings seen since the start of this run */
    float heat;        /* 40 heat wanted, 0..1 of full heat */
    float cuts;        /* 44 how often power went to 0 without the reading being over the target, this run (should stay 0) */
    float rise;        /* 48 heater NTC change per call, smoothed (C) */
    float soft;        /* 52 both loops' strength, 1 = normal; less after every swing (stronger heater, slower sensor) */
    float ref;         /* 56 swing check: highest / lowest power since the last turn */
} cc2_t;

/* piecewise linear, x -> y on the heat curve (both columns rise) */
static inline float cc_curve(const float *x, const float *y, float v)
{
    int i = 0;
    if (!(v > 0.0f)) return 0.0f;         /* also NaN */
    if (v >= 1.0f) return 1.0f;
    while (i < NCURVE - 2 && v >= x[i + 1]) i++;
    return y[i] + (v - x[i]) * (y[i + 1] - y[i]) / (x[i + 1] - x[i]);
}

static inline float cc_clamp(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

/* init: first call of a run, or somebody else (factory warm-up) set the power since. st->u = that power. */
static inline float cc2_core(cc2_t *st, float Ts, float Tn, float Tr, int init, float lim, float own)
{
    float cap = Tr + CC2_CAP_LOW;
    if (Tr >= 68.0f) cap = Tr + cc_clamp(30.0f + CC2_CAP_HI_K * (Tr - 68.0f), 30.0f, CC2_CAP_HI_MAX);
    if (cap > CC2_CAP_MAX) cap = CC2_CAP_MAX;
    float cut = cc_clamp(cap + CC_CUT, 0.0f, CC_CUT_MAX);
    float fade = CC_FADE;
    if (own < CC2_CAP_MAX) {
        if (cap > own) cap = own;
        cut = cc_clamp(cap + CC_CUT, 0.0f, own + CC_OWNCUT);
    }
    if (lim > 0.0f) { cap = lim; cut = cc_clamp(lim + CC_LIMCUT, 0.0f, CC_LIMCUT_MAX); fade = 0.5f; }
    st->cap = cap;

    const float u_was = st->u;
    if (init) {
        st->need = NEED0 * (Tr - 20.0f);
        st->tn = Tn; st->rise = 0.0f; st->cuts = 0.0f; st->trim = 0.0f;
        st->soft = 1.0f; st->ref = 0.0f; st->dir = 0; st->swings = 0;
    } else if (st->tr != (uint8_t)Tr) {
        st->need += NEED0 * (Tr - (float)st->tr);      /* new target: shift the need, don't relearn it */
    }
    st->tr = (uint8_t)Tr;
    st->rise += ((Tn - st->tn) - st->rise) * 0.35f;
    st->tn = Tn; st->ts = Ts;

    /* 1. air loop */
    const float ka = K_AIR * st->soft, kh = K_HEAT * st->soft;
    float err = Tr - Ts;
    float aim = Ts + ka * err + st->need;
    int limited = aim >= cap;
    if (limited) aim = cap;
    if (err > 0.0f ? !limited : u_was > 0.0f)          /* learn only while the power can follow */
        st->need += (ka * st->soft * CC_DT / TI_AIR) * cc_clamp(err, -E_MAX, E_MAX);
    st->need = cc_clamp(st->need, 0.0f, cap - Tr);
    st->aim = aim;

    /* 2. heater loop */
    float off = aim - Tn;
    float q = (aim - Ts) * FF_HEAT + kh * (off - (TD_HEAT / CC_DT) * st->rise);
    if (init) st->trim = cc_clamp(cc_curve(CC_UH, CC_QH, u_was) - q, 0.0f, I_MAX);     /* take over without a step */
    q += st->trim;
    if (!(q > 1.0f && off > 0.0f) && !(q < 0.0f && off < 0.0f))
        st->trim = cc_clamp(st->trim + (kh * st->soft * CC_DT / TI_HEAT) * off, I_MIN, I_MAX);
    st->heat = q;

    /* 3. power that gives this heat */
    if (Tn > cut - fade) q = cc_clamp(q, 0.0f, 1.0f) * cc_clamp((cut - Tn) / fade, 0.0f, 1.0f);
    float u = cc_curve(CC_QH, CC_UH, q);
    st->mode = init ? 1 : limited ? 4 : 2;
    float low = CC_LOW * cc_clamp(1.0f + err * (1.0f / CC_OVER), 0.0f, 1.0f);   /* fades out from the target to CC_OVER over it */
    if (err < -CC_OVER) st->mode = 3;
    if (u < low) u = low;
    if (!(Tn < cut)) { u = 0.0f; st->mode = 5; }       /* safety net, also for a NaN */
    if (!(u >= 0.0f)) u = 0.0f;
    if (u == 0.0f && u_was > 0.0f && err > -CC_OVER && st->cuts < 999.0f) st->cuts += 1.0f;
    st->u = u;

    /* swing check: a chamber that still swings (heater or sensors unlike the measured ones) gets gentler control */
    if (!st->dir) {
        if (u > st->ref) st->ref = u;
        if (st->ref - u >= CC_SWING) { st->dir = 1; st->ref = u; }
    } else {
        if (u < st->ref) st->ref = u;
        if (u - st->ref >= CC_SWING) {
            st->dir = 0; st->ref = u;
            if (st->swings < 255) st->swings++;
            st->soft = cc_clamp(st->soft * CC_SOFTER, CC_SOFT_MIN, 1.0f);
        }
    }
    return u;
}
