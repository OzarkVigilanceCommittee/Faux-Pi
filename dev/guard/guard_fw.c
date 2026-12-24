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
#define RD_PTR    ((volatile uint32_t *)0x20000174u)    /* -> sensor block, calibrated reading x10 at +0x60 */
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
#define FAULTS    (*(volatile uint16_t *)0x20000168u)     /* E1 to E5: two bits each, left and right */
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
#define FAN_HOT 1000            /* after an E code the fan stays on while the heater is over 100 C ... */
#define STUCK_C 1350            /* ... and a heater still at 135 C ... */
#define STUCK_MS 120000u        /* ... 2 minutes after its power went off isn't under control: both chambers off */

/* fixed entry points (guard_build.py HOOKS); the word at +16 is replaced by a jump to whatever
 * drew the screen before (on-screen calibration, Always On timer or the factory), the one at +28 to
 * whatever read the keys before (on-screen calibration or the factory). */
#ifndef GUARD_HOST                      /* the PC build for the long simulated runs (test_stops_sim.py) has no entry code */
__attribute__((naked, section(".entry"), used)) void guard_entry(void)
{
    __asm__ volatile(
        "b.w 1f\n b.w 2f\n b.w 3f\n b.w 4f\n"
        "guard_next: .word 0xFFFFFFFF\n"
        "b.w heat_cmd\n b.w 6f\n"
        "guard_keys_next: .word 0xFFFFFFFF\n"
        "b.w 7f\n"
        "1: push {r3, r12, lr}\n mov r1, r0\n movs r0, #0\n bl guard_pwm\n pop {r3, r12, pc}\n"
        "2: push {r3, r12, lr}\n mov r1, r0\n movs r0, #1\n bl guard_pwm\n pop {r3, r12, pc}\n"
        "3: push {r3, lr}\n bl guard_tick\n pop {r3, lr}\n ldr r0, =0x0800427D\n bx r0\n"
        "4: push {r3, lr}\n bl guard_screen\n pop {r3, lr}\n b guard_next\n"
        "6: push {r3, lr}\n bl guard_keys\n pop {r3, lr}\n cmp r0, #0\n beq guard_keys_next\n bx lr\n"
        "7: push {r3, lr}\n bl guard_fault\n pop {r3, pc}\n .ltorg\n");
}
#endif

static inline int practice(int ch);                     /* heat held off by the J26 practice cutout */
static inline int fan_on(int ch) { return (GPIOB_OCTL >> ch) & 1u; }
static inline int may_heat(int ch) { return fan_on(ch) && !(GD->magic == GUARD_MAGIC && GD->c[ch].stop); }

/* replaces the factory's two "set heater output" routines: every heater write goes through here */
__attribute__((used)) void guard_pwm(int ch, uint32_t duty)
{
    uint8_t fix = GD->magic == GUARD_MAGIC ? GD->c[ch].fix : 0u;
    if (fix && fix <= 100u) duty = fix * 8u;            /* heater limit map: this power, whatever the control asks for */
    DUTY50[ch] = duty;
    PWM(ch) = may_heat(ch) && !practice(ch) ? duty : 0u;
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
enum { EV_HELD = 5, EV_FREE = 6, EV_CLEARED = 7, EV_LIMIT = 8, EV_FIX = 9, EV_FIXEND = 10, EV_FAULT = 17, EV_BOTH = 18 };
enum { END_HEATER = 1, END_SETTING = 2, END_LAPTOP = 3, END_STOPPED = 4, END_CMD = 5 };     /* value with EV_FIXEND */
#ifdef GUARD_HOST
void (*host_tell)(const char *);
#endif
static void tell(int ch, int ev, int value)
{
    char *s = (char *)GD->tx, *p = s;
    *p++ = '$'; *p++ = 'F'; *p++ = 'P'; *p++ = 'G';
    p = put(p, (int32_t)MS); p = put(p, ch); p = put(p, ev);
    p = put(p, air100(ch) / 10); p = put(p, NTC[ch]); p = put(p, (int32_t)(DUTY50[ch] / 8u)); p = put(p, value);
    *p++ = '\r'; *p++ = '\n';
#ifdef GUARD_HOST
    *p = 0; if (host_tell) host_tell(s);
#endif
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

/* fixed power over: the normal control takes over from the power that was on, without a step (it sees DUTY50 differ from its own) */
static void fix_end(int ch, int why)
{
    if (why == END_HEATER) GD->watch[ch] = 1u;
    GD->c[ch].fix = 0u; GD->fix_left[ch] = 0u; GD->fix_told[ch] = 0u;
    tell(ch, EV_FIXEND, why);
}

static __attribute__((noinline)) void stopped(int ch, int why)
{
    volatile guard_ch *c = &GD->c[ch];
    c->stop = (uint8_t)why; c->stop_at = MS;
    c->lim = 0; c->fix = 0; GD->watch[ch] = 0; GD->fix_told[ch] = 0; GD->fix_left[ch] = 0;
}

static void stop(int ch, int why)
{
    tell(ch, why, GD->c[ch].lim);
    stopped(ch, why);
    chamber_off(ch);
}

static uint32_t faults_of(int ch) { return FAULTS & (0x155u << ch); }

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

#include "heat_fw.c"
static inline int practice(int ch) { return GD->magic == GUARD_MAGIC && HT->c[ch].off; }

/* What the dryer's fault screen gets to see. The factory already records every E code per chamber and switches off
 * that chamber's heater; this screen then switches both chambers off. A fault of one chamber is kept from it: that
 * chamber stops here, the other goes on. Both chambers in trouble, a code we don't know, or a heater that stays hot
 * without power: the factory's way, both off. */
PART1 __attribute__((used)) uint32_t guard_fault(void)
{
    volatile guard_t *g = GD;
    uint32_t f = FAULTS;
    int ch, sides = 0;
    if (!f || g->magic != GUARD_MAGIC) return f;
    for (ch = 0; ch < 2; ch++) {
        uint32_t b = faults_of(ch) >> ch, e = 0;
        if (!b) continue;
        sides++;
        while (!(b & 1u)) { b >>= 2; e++; }
        if (g->c[ch].stop >= STOP_E1) continue;
        stopped(ch, STOP_E1 + (int)e);
        tell(ch, EV_FAULT, (int)e + 1);
        if (TGT[ch] || NTC[ch] >= 600) chamber_off(ch);
    }
    return sides == 1 && !(f >> 10) && !g->both ? 0u : f;
}

__attribute__((used)) void guard_tick(void)     /* every 100 ms, from the factory's main loop */
{
    volatile guard_t *g = GD;
    uint32_t now = MS, dt, i;
    if (g->magic != GUARD_MAGIC || now < g->last) {             /* power-up or restart */
        for (i = 0; i < sizeof(guard_t) / 4u; i++) ((volatile uint32_t *)g)[i] = 0u;
        for (i = 0; i < sizeof(heat_t) / 4u; i++) ((volatile uint32_t *)HT)[i] = 0u;
        g->last = now; g->magic = GUARD_MAGIC;
        heat_load();
    }
    dt = now - g->last; g->last = now;
    if (dt > 2000u) dt = 2000u;
    int sample = now - HT->t2 >= 2000u;
    if (sample) HT->t2 = now;
    for (int ch = 0; ch < 2; ch++) {
        volatile guard_ch *c = &g->c[ch];
        if (c->stop) {
            AUTOCNT[ch] = 0u;                                   /* AUTO may not start it again */
            int press = KEYS & 15u;                             /* a short press, seen when the finger lifts */
            if (TGT[ch]) { chamber_off(ch); press |= CHAMBER_HELD; }    /* long press on the chamber button: it just asked to start */
            else if (FANCNT[ch]) GPIOB_BOP = 1u << ch;          /* fan run-on */
            if (c->stop >= STOP_E1) {
                if (NTC[ch] >= FAN_HOT) FANCNT[ch] = RUNON;
                if (NTC[ch] >= STUCK_C && now - c->stop_at >= STUCK_MS && !g->both) { g->both = 1u; FAULTS |= (uint16_t)(1u << ch); tell(ch, EV_BOTH, 0); }
                if (faults_of(ch)) press = 0;                   /* the message stays as long as the fault does */
            }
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
        int hold = (c->lim || c->fix) && c->rise > 0 && NTC[ch] + 4 * c->rise >= LIM_CUT * 10;
        /* heater limit map: fixed power, only at settings of 90 C and up; ends by itself */
        if (c->fix || g->fix_told[ch]) {
            int32_t left = (int32_t)g->fix_left[ch] - 1;
            if (!c->fix) fix_end(ch, END_CMD);
            else if (TGT[ch] < LIM_SET) fix_end(ch, END_STOPPED);
            else if (c->fix < FIX_LO || c->fix > 100u || left <= 0 || left > (int32_t)FIX_TICKS) fix_end(ch, END_LAPTOP);
            else if (!(NTC[ch] < FIX_END * 10) || NTC[ch] == -32768) fix_end(ch, END_HEATER);
            else if (*(volatile int32_t *)(RD_PTR[ch] + 0x60u) >= (int32_t)(TGT[ch] - 2u) * 10) fix_end(ch, END_SETTING);
            else {
                g->fix_left[ch] = (uint16_t)left; DUTY50[ch] = c->fix * 8u;
                if (c->fix != g->fix_told[ch]) { g->fix_told[ch] = c->fix; tell(ch, EV_FIX, c->fix); }
            }
        }
        if (!run || NTC[ch] < 1300) g->watch[ch] = 0u;
        uint32_t want = (run && may_heat(ch) && !hold) ? DUTY50[ch] : 0u;
        volatile heat_ch *w = &HT->c[ch];
        if (!run) { w->n = 0u; w->off = 0u; w->low = 0; w->qs = 1.0f; }
        if (w->off) w->off--;
        uint32_t out = w->off ? 0u : want;                      /* practice cutout: off, but everything here goes on as if the power were on */
        if (PWM(ch) != out) PWM(ch) = out;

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
            if ((c->lim || c->fix || g->watch[ch]) && tn >= LIM_CUT * 10) stop(ch, STOP_HOT);
            else if (c->fan_ms >= FAN_MS) stop(ch, STOP_FAN);
            else if (c->cold_ms >= COLD_MS) stop(ch, STOP_SENSOR);
            else if (air_not_warming(c)) stop(ch, STOP_AIR);
        }

        /* heater watch and heater test */
        if (sample && run && !c->stop) {
            if (HT->st == HT_RUN && HT->ch == ch) test_sample(ch, now, want);
            if (TGT[ch]) watch(ch, fan_on(ch) ? want : 0u, air / 10, !c->lim && !c->fix);      /* no fan: no heat either */
        }
    }
    heat_keep();
}

/* right before the dryer reads its keys: keys during the heater test. Returns 1 while the test's menu line shows: then the
 * dryer's own key code is skipped, so a key pressed this very moment can't open a settings page behind it. */
__attribute__((used)) int guard_keys(void)
{
    if (GD->magic != GUARD_MAGIC) return 0;
    test_keys(MS);
    return HT->st == HT_MENU;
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
    uint8_t w[6];
    if (g->magic != GUARD_MAGIC || SCREEN != 6u) return f;
    uint8_t why = g->c[ch].stop;
    if (!why && g->c[1 - ch].stop >= STOP_E1) { ch = 1 - ch; why = g->c[ch].stop; }     /* an E code shows whichever chamber is selected */
    if (why >= STOP_E1) {                                       /* "L E1" or "r E1", as the chamber */
        int on = (MS & 2047u) < 1536u;
        for (i = 0; i < 6; i++) w[i] = 0u;
        if (on) { w[0] = ch ? 0x06u : 0x1Au; w[2] = 0x9Eu; w[3] = ((const volatile uint8_t *)0x080069C4u)[why - STOP_E1 + 1u]; }
    } else if (why) { int blank = (MS & 2047u) >= 1536u; for (i = 0; i < 6; i++) w[i] = blank ? 0u : WORDS[why][i]; }
    else if (!test_word(ch, w)) return f;
    for (i = 0; i < 20; i++) g->frame[i] = f[i];
    for (i = 0; i < 6; i++) g->frame[14 + i] = (uint8_t)((f[14 + i] & 1u) | (w[i] & 0xFEu));
    return (const uint8_t *)g->frame;
}
