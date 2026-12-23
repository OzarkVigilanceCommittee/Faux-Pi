/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Convection Cooking 2: model-based heater power (DEV). The same file is built for the dryer
 * (arm-none-eabi-gcc) and for the PC (test reference), so both give the same answer.
 *
 * Every 2 s (when the factory would run its PID) it:
 *  1. updates a model of the chamber - element, air, sensor, heater NTC and a slow "leak" term -
 *     from the last power and corrects it with the two readings (a steady-state Kalman filter);
 *  2. picks the power that puts the predicted sensor reading on target 30 s ahead;
 *  3. coasts (power 0) if the heat already stored would carry the reading past the target at any
 *     point in the next 4 minutes;
 *  4. keeps an element limit: target + 30 C, with more headroom at high settings (+0.5 C per C of
 *     target above 68 C, at most +40, never above 130 C: the factory cutoff is 140). Power is capped
 *     at what the model says keeps the heater NTC at the limit 20 s from now; cut 2 C over it.
 *     After a cut, power comes back at most 5 % per step (stops the on/off saw-tooth seen in the
 *     2026-12-20 45 C anneal warm-up).
 */
#include <stdint.h>
#include "cc2_params.h"

#ifndef CC2_CAP_LOW
#define CC2_CAP_LOW 30.0f     /* element limit above the target under 68 C (factory warm-up: 30; factory PID: 20) */
#endif
#ifndef CC2_CAP_HI_K
#define CC2_CAP_HI_K 0.5f     /* extra element headroom per C of target above 68 C (0 = +30 at every setting) */
#endif
#define CC2_CAP_HI_MAX 40.0f  /* most headroom above the target */
#define CC2_CAP_MAX 130.0f    /* element limit never above this (factory element cutoff 140 C) */
#define CC2_RISE 0.05f        /* most power added per 2 s step after the element limit cut it (cuts are immediate) */
#define CC2_TRIM_K 0.002f     /* slow trim: removes the last tenths of offset between model and reading */
#define CC2_TRIM_MAX 2.0f

typedef struct {
    float x[5];        /* 0 element, 4 air, 8 sensor, 12 heater NTC, 16 leak/forcing */
    float u;           /* 20 power 0..1 */
    float pk;          /* 24 highest predicted reading (coast check) */
    uint32_t last;     /* 28 ms of last call */
    uint32_t mine;     /* 32 duty this routine set (0..800) */
    uint8_t mode;      /* 36 1 start, 2 drive, 3 coast, 4 element limit, 5 element over limit */
    uint8_t pad[3];
    float raw;         /* 40 unlimited power choice */
    float room;        /* 44 effective room temperature the model has learned (leak term / LA) */
    float trim;        /* 48 slow trim added to the target (C) */
    float tn_prev;     /* 52 heater sensor at the last call (C) */
} cc2_t;

static inline float cc2_core(cc2_t *st, float Ts, float Tn, float Tr, int init)
{
    float *x = st->x;
    float cap;
    if (Tr >= 68.0f) {
        float head = 30.0f + CC2_CAP_HI_K * (Tr - 68.0f);
        if (head > CC2_CAP_HI_MAX) head = CC2_CAP_HI_MAX;
        cap = Tr + head;
    } else {
        cap = Tr + CC2_CAP_LOW;
    }
    if (cap > CC2_CAP_MAX) cap = CC2_CAP_MAX;
    int i, j;
    const float u_was = st->u;
    const int limited = !init && st->mode >= 4;   /* at the element limit last time */
    if (init) {
        x[0] = Tn; x[1] = Ts; x[2] = Ts; x[3] = Tn;
        x[4] = CC2_LA * Ts - CC2_KA * (Tn - Ts);
        st->u = 0.0f;
        st->trim = 0.0f;
        st->tn_prev = Tn;
        st->mode = 1;
    } else {
        float xn[5];
        for (i = 0; i < 5; i++) {
            float acc = CC2_B[i] * st->u;
            for (j = 0; j < 5; j++) acc += CC2_A[5 * i + j] * x[j];
            xn[i] = acc;
        }
        for (i = 0; i < 5; i++) x[i] = xn[i];
        st->mode = 2;
    }
    {
        float i0 = Ts - x[2], i1 = Tn - x[3];
        for (i = 0; i < 5; i++) x[i] = x[i] + (CC2_K[2 * i] * i0 + CC2_K[2 * i + 1] * i1);
    }
    st->room = x[4] * (1.0f / CC2_LA);
    float pred = 0.0f;
    for (j = 0; j < 5; j++) pred += CC2_R[j] * x[j];
    {   /* trim: only while holding near the target, so warm-up and lid dips don't wind it up */
        float err = Tr - Ts;
        if (st->mode == 2 && err < 1.0f && err > -1.0f) {
            float t = st->trim + err * CC2_TRIM_K;
            if (t > CC2_TRIM_MAX) t = CC2_TRIM_MAX;
            if (t < -CC2_TRIM_MAX) t = -CC2_TRIM_MAX;
            st->trim = t;
        }
    }
    float aim = Tr + st->trim;
    float u = (aim - pred) * CC2_INVG;
    st->raw = u;
    float pk = -1000.0f;
    for (i = 0; i < CC2_NCOAST; i++) {
        float p = 0.0f;
        for (j = 0; j < 5; j++) p += CC2_RC[5 * i + j] * x[j];
        if (p > pk) pk = p;
    }
    st->pk = pk;
    if (pk > aim) { u = 0.0f; st->mode = 3; }
    /* element headroom: the most power that keeps the model's heater NTC at or under the limit
       20 s from now (smooth: no on/off chatter from a noisy or lagging reading) */
    st->tn_prev = Tn;
    float nx = 0.0f;
    for (j = 0; j < 5; j++) nx += CC2_RN[j] * x[j];
    float hi = (cap - nx) * CC2_INVGN;
    if (hi > 1.0f) hi = 1.0f;
    if (hi < 0.0f) hi = 0.0f;
    if (Tn >= cap + 2.0f) { u = 0.0f; st->mode = 5; }
    if (u > hi) { u = hi; st->mode = 4; }
    if (limited && u > u_was + CC2_RISE) { u = u_was + CC2_RISE; st->mode = 4; }   /* climb back gently: no saw-tooth */
    if (!(u >= 0.0f)) u = 0.0f;          /* also catches NaN */
    st->u = u;
    return u;
}
