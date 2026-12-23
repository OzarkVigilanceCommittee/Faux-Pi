/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Safety stops, dryer side (DEV). See guard_build.py for what each stop does and how it hooks in. */
#include "guard.h"

#define MS        (*(volatile uint32_t *)0x20000020u)
#define TGT       ((volatile uint8_t *)0x20000550u)     /* running target per chamber, 0 = off */
#define POST_BLK  0x2000054Cu
#define CNT       ((volatile uint32_t *)0x20000540u)    /* time left, s */
#define SETTINGS  ((volatile uint8_t *)0x20000748u)
#define SETT(ch)  ((volatile uint8_t *)0x2000055Eu + 2 * (ch))   /* temperature setting: C, then the same in F */
#define FANCNT    ((volatile uint8_t *)0x20000562u)     /* fan-off countdown, s */
#define AUTOCNT   ((volatile uint16_t *)0x20000014u)    /* AUTO: ticks the air has been too humid */
#define DUTY50    ((volatile uint32_t *)(0x2000056Cu + 0x50u))   /* power asked for, 0..800 */
#define NTC       ((volatile int16_t *)0x200001CEu)     /* heater sensor x10, -32768 = no reading */
#define AHT(ch)   ((volatile uint8_t *)((ch) ? 0x200000CEu : 0x20000046u))  /* air sensor's own temperature bytes */
#define KEYS      (*(volatile uint8_t *)0x20000553u)    /* new-press bits */
#define CHAMBER_HELD (*(volatile uint8_t *)0x20000554u) /* not 0 while a finger is on the chamber button */
#define SELECTED  (*(volatile uint8_t *)0x200004CCu)
#define SCREEN    (*(volatile uint8_t *)0x20000534u)    /* 6 = normal screen */
#define PWM(ch)   (*(volatile uint32_t *)(0x40012C38u + 4u * (uint32_t)(ch)))
#define GPIOB_OCTL (*(volatile uint32_t *)0x40010C0Cu)
#define GPIOB_BOP  (*(volatile uint32_t *)0x40010C10u)
#define USART_ST  (*(volatile uint32_t *)0x40013800u)
#define USART_DT  (*(volatile uint32_t *)0x40013804u)
#define post_target ((void (*)(uint32_t, uint32_t))0x08001119u)

#define NEAR_FULL 680u          /* 85 % power (of 800), average over the 2 minutes. Not heat: from 45 to 85 % power the heat control is
                                 * holding the heater at its limit, and a lid left open would stop the chamber (real run 12-19 23:39) */
#define FALL_2MIN 150           /* C x100 the air reading must have fallen in 2 minutes ... */
#define FALL_1MIN 50            /* ... and in the last of them ... */
#define NO_RISE   50            /* ... without coming up this much at any point */
#define FLAT_AIR 5000           /* under 50 C the air must warm up at full power; staying level is enough to stop (real runs: +2.8 C or more in every 2 minutes) */
#define KE 1.2434f              /* heater model (cc2_params.h fit): C/s at full power */
#define BE 0.012104f            /* and the share of (heater - air) it gives to the air each second */
#define EX_MIN 25.0f            /* only judged when the heater should be at least this far above the air */
#define EX_SHARE 0.15f          /* it must show at least this share of it (real runs: never under 0.42) */
#define COLD_MS 30000u
#define FAN_MS 30000u
#define HELD_MS 3000u
#define TOP (*(const volatile uint8_t *)0x080010ACu)    /* this build's heat level, C: the factory's own limit byte, set by step 4 */
#define RUNON 120               /* fan run-on after a safety stop, s */

/* fixed entry points (guard_build.py HOOKS); the word at +16 is replaced by a jump to whatever
 * drew the screen before (on-screen calibration, Always On timer or the factory). */
#ifndef GUARD_HOST                      /* the PC build for the long simulated runs (test_stops_sim.py) has no entry code */
__attribute__((naked, section(".entry"), used)) void guard_entry(void)
{
    __asm__ volatile(
        "b.w 1f\n b.w 2f\n b.w 3f\n b.w 4f\n"
        "guard_next: .word 0xFFFFFFFF\n"
        "1: push {r3, r12, lr}\n mov r1, r0\n movs r0, #0\n bl guard_pwm\n pop {r3, r12, pc}\n"
        "2: push {r3, r12, lr}\n mov r1, r0\n movs r0, #1\n bl guard_pwm\n pop {r3, r12, pc}\n"
        "3: push {r3, lr}\n bl guard_tick\n pop {r3, lr}\n ldr r0, =0x0800427D\n bx r0\n"
        "4: push {r3, lr}\n bl guard_screen\n pop {r3, lr}\n b guard_next\n .ltorg\n");
}
#endif

static inline int fan_on(int ch) { return (GPIOB_OCTL >> ch) & 1u; }
static inline int may_heat(int ch) { return fan_on(ch) && !(GD->magic == GUARD_MAGIC && GD->c[ch].stop); }

/* replaces the factory's two "set heater output" routines: every heater write goes through here */
__attribute__((used)) void guard_pwm(int ch, uint32_t duty)
{
    DUTY50[ch] = duty;
    PWM(ch) = may_heat(ch) ? duty : 0u;
}

static char *put(char *p, int32_t v)
{
    char b[12]; int n = 0; uint32_t u = v < 0 ? (uint32_t)-v : (uint32_t)v;
    *p++ = ',';
    if (v < 0) *p++ = '-';
    do { b[n++] = (char)('0' + u % 10u); u /= 10u; } while (u);
    while (n) *p++ = b[--n];
    return p;
}

static int32_t air100(int ch)
{
    volatile uint8_t *a = AHT(ch);
    uint32_t raw = ((uint32_t)(a[0] & 15u) << 16) | ((uint32_t)a[1] << 8) | a[2];
    return (int32_t)((raw * 625u) >> 15) - 5000;        /* raw * 200 / 2^20 - 50, x100 */
}

/* $FPG,<ms>,<chamber>,<event>,<air x10>,<heater x10>,<power asked %>,<value> */
enum { EV_HELD = 5, EV_FREE = 6, EV_CLEARED = 7, EV_LIMIT = 8 };
static void tell(int ch, int ev, int value)
{
    char *s = (char *)GD->tx, *p = s;
    *p++ = '$'; *p++ = 'F'; *p++ = 'P'; *p++ = 'G';
    p = put(p, (int32_t)MS); p = put(p, ch); p = put(p, ev);
    p = put(p, air100(ch) / 10); p = put(p, NTC[ch]); p = put(p, (int32_t)(DUTY50[ch] / 8u)); p = put(p, value);
    *p++ = '\r'; *p++ = '\n';
    for (; s < p; s++) {
        uint32_t w = 40000u;
        while (!(USART_ST & 0x80u)) if (!--w) return;
        USART_DT = (uint8_t)*s;
    }
}

static void chamber_off(int ch)                 /* the factory's own stop, for one chamber */
{
    PWM(ch) = 0u;
    TGT[ch] = 0u;
    CNT[ch] = SETTINGS[ch ? 10 : 5] * 1800u;
    post_target(0x81u, POST_BLK);
    GPIOB_BOP = 1u << ch;                       /* fan on, and keep it on for a while */
    FANCNT[ch] = RUNON;
}

static void stop(int ch, int why)
{
    volatile guard_ch *c = &GD->c[ch];
    c->stop = (uint8_t)why; c->stop_at = MS;
    tell(ch, why, c->lim);
    c->lim = 0;
    chamber_off(ch);
}

/* how much of its full heat the heater gives at this power (0..800), x800: fitted to the developer's real runs of
 * 12-19 to 12-21 on both chambers. Nearly all of it from 45 % up, very little under 15 %. */
static uint32_t heat800(uint32_t duty)
{
    static const uint16_t X[] = {0, 80, 160, 200, 240, 296, 360, 800}, Y[] = {0, 40, 112, 224, 384, 560, 704, 800};
    int i = 1;
    if (duty >= 800u) return 800u;
    while (duty > X[i]) i++;
    return Y[i - 1] + (duty - X[i - 1]) * (uint32_t)(Y[i] - Y[i - 1]) / (uint32_t)(X[i] - X[i - 1]);
}

static int air_not_warming(volatile guard_ch *c)
{
    uint32_t sum = 0; int i, lo = c->air[0], now = c->air[NS - 1];
    if (c->n < NS) return 0;
    for (i = 1; i < NS; i++) {
        sum += c->pw[i];
        if (c->air[i] < lo) lo = c->air[i];
        if (c->air[i] - lo >= NO_RISE) return 0;
    }
    if (sum < NEAR_FULL * (NS - 1)) return 0;
    return now < FLAT_AIR || (c->air[0] - now >= FALL_2MIN && c->air[NS / 2] - now >= FALL_1MIN);
}

__attribute__((used)) void guard_tick(void)     /* every 100 ms, from the factory's main loop */
{
    volatile guard_t *g = GD;
    uint32_t now = MS, dt, i;
    if (g->magic != GUARD_MAGIC || now < g->last) {             /* power-up or restart */
        for (i = 0; i < sizeof(guard_t) / 4u; i++) ((volatile uint32_t *)g)[i] = 0u;
        g->last = now; g->magic = GUARD_MAGIC;
    }
    dt = now - g->last; g->last = now;
    if (dt > 2000u) dt = 2000u;
    for (int ch = 0; ch < 2; ch++) {
        volatile guard_ch *c = &g->c[ch];
        if (c->stop) {
            AUTOCNT[ch] = 0u;                                   /* AUTO may not start it again */
            int press = KEYS & 15u;                             /* a short press, seen when the finger lifts */
            if (TGT[ch]) { chamber_off(ch); press |= CHAMBER_HELD; }    /* long press on the chamber button: it just asked to start */
            else if (FANCNT[ch]) GPIOB_BOP = 1u << ch;          /* fan run-on */
            if (press && (SELECTED ? 1 : 0) == ch && SCREEN == 6u && now - c->stop_at > 1000u) {
                KEYS = 0u; c->stop = 0u;                        /* seen: this press only clears the message */
                tell(ch, EV_CLEARED, 0);
            }
        }
        /* a saved setting above this build's heat level (saved with a higher one, or damaged) comes down to it */
        uint32_t topf = TOP * 9u / 5u + 32u, most = SETTINGS[0] == 1u ? topf : TOP;     /* the saved one may still be in Fahrenheit */
        if (SETTINGS[ch ? 8 : 3] > most) SETTINGS[ch ? 8 : 3] = (uint8_t)most;
        if (SETT(ch)[0] > TOP) SETT(ch)[0] = TOP;
        if (SETT(ch)[1] > topf) SETT(ch)[1] = (uint8_t)topf;
        if (TGT[ch] > TOP) { TGT[ch] = TOP; post_target(0x81u, POST_BLK); }
        int run = TGT[ch] != 0u;
        if (run) FANCNT[ch] = 0u;                               /* quick-restart fan edge case: old countdown after a quick restart */

        /* no heat while the fan output is off */
        if (run && !fan_on(ch)) {
            c->fan_ms += dt;                                    /* at a normal start the fan comes on within 2 s: not reported */
            if (!c->held && c->fan_ms >= HELD_MS) { c->held = 1u; tell(ch, EV_HELD, 0); }
        } else {
            if (c->held) { c->held = 0u; if (run) tell(ch, EV_FREE, 0); }
            c->fan_ms = 0u;
        }
        /* limit test: power off early when the heater climbs so fast it would pass 137 C in the next 4 s */
        if (now - g->t1 >= 1000u) { c->rise = (int16_t)(NTC[ch] - c->tn1); c->tn1 = NTC[ch]; if (ch) g->t1 = now; }
        int hold = c->lim && c->rise > 0 && NTC[ch] + 4 * c->rise >= LIM_CUT * 10;
        uint32_t want = (run && may_heat(ch) && !hold) ? DUTY50[ch] : 0u;
        if (PWM(ch) != want) PWM(ch) = want;

        /* what the heater should have done with the power it got */
        uint32_t heat = heat800(want);
        float ex = c->ex, s = (float)dt * 0.001f;
        ex += s * (KE * (1.0f / 800.0f) * (float)heat - BE * ex);
        c->ex = ex;
        int32_t air = air100(ch), tn = NTC[ch];
        if (run && tn != -32768 && ex > EX_MIN && (float)(tn * 10 - air) < EX_SHARE * 100.0f * ex) c->cold_ms += dt;
        else c->cold_ms = 0u;

        /* near full power while the air gets cooler, or stays level in a cold chamber */
        if (!run) { c->n = 0u; c->pacc = 0u; c->pn = 0u; c->t10 = now; }
        else {
            c->pacc += want; c->pn++;
            if (now - c->t10 >= 10000u) {
                if (c->n < NS) c->n++;
                for (i = 0; i < NS - 1u; i++) { c->air[i] = c->air[i + 1u]; c->pw[i] = c->pw[i + 1u]; }
                c->air[NS - 1] = (int16_t)air; c->pw[NS - 1] = (uint16_t)(c->pacc / c->pn);
                c->pacc = 0u; c->pn = 0u; c->t10 = now;
            }
        }

        /* heater limit test: only at settings of 90 C and up, gone when the chamber stops */
        if (c->lim && (TGT[ch] < LIM_SET || !guard_limit(ch))) c->lim = 0u;
        if (c->lim != c->lim_told) { c->lim_told = c->lim; tell(ch, EV_LIMIT, c->lim); }

        if (run && !c->stop) {
            if (c->lim && tn >= LIM_CUT * 10) stop(ch, STOP_HOT);
            else if (c->fan_ms >= FAN_MS) stop(ch, STOP_FAN);
            else if (c->cold_ms >= COLD_MS) stop(ch, STOP_SENSOR);
            else if (air_not_warming(c)) stop(ch, STOP_AIR);
        }
    }
}

/* the reason, in the six big letters CAL and AnnEAL use (a80 b40 c20 d10 f08 g04 e02) */
static const uint8_t WORDS[5][6] = {
    {0, 0, 0, 0, 0, 0},
    {0x26, 0x36, 0x00, 0xEE, 0x20, 0x06},       /* no Air  near full power, air not getting warmer */
    {0xBC, 0x9E, 0x26, 0xBC, 0x36, 0x06},       /* SEnSor  heater sensor doesn't follow the heater */
    {0x6E, 0x36, 0x1E, 0x00, 0x00, 0x00},       /* Hot     137 C during a heater limit test */
    {0x26, 0x36, 0x00, 0x8E, 0xEE, 0x26},       /* no FAn  fan output off for 30 s */
};

__attribute__((used)) const uint8_t *guard_screen(const uint8_t *f)
{
    volatile guard_t *g = GD;
    int i, ch = SELECTED ? 1 : 0;
    uint8_t why = g->magic == GUARD_MAGIC ? g->c[ch].stop : 0u;
    if (!why || why > STOP_FAN || SCREEN != 6u) return f;
    int blank = (MS & 2047u) >= 1536u;
    for (i = 0; i < 20; i++) g->frame[i] = f[i];
    for (i = 0; i < 6; i++) g->frame[14 + i] = (uint8_t)((f[14 + i] & 1u) | (blank ? 0u : WORDS[why][i]));
    return (const uint8_t *)g->frame;
}
