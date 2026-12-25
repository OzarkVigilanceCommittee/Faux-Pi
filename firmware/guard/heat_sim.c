/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * PC simulation for test_heat_sim.py: the dryer's own C code (safety stops, heater watch and test, Convection Cooking 3)
 * with the dryer's registers and flash page at their real addresses, driving one fitted chamber whose heater may switch
 * itself off. An hour of dryer time takes about 5 ms. */
#define _GNU_SOURCE
#define GUARD_HOST
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include "guard_fw.c"
#include "../cc2/cc2_core.h"
#include "../cc2/fit/plant.c"

static int up, nlog; static char logs[400][80]; static double logt[400], T;
static void on_tell(const char *s) { if (nlog < 400) { strncpy(logs[nlog], s, 79); logt[nlog++] = T; } }
static int map(uint32_t a, uint32_t n) { return mmap((void *)(uintptr_t)a, n, 7, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) != (void *)(uintptr_t)a; }
int sim_init(void)
{
    if (up) return 0;
    if (map(0x20000000u, 0x3000) || map(0x40010000u, 0x4000) || map(0x08000000u, 0x20000)) return 1;
    up = 1; host_tell = on_tell; *(uint8_t *)0x08001119 = 0xC3;          /* the factory's "new target" call: does nothing here */
    memset((void *)0x0801F000, 0xFF, 2048); return 0;
}
void sim_page(uint8_t *b, int set) { if (set) memcpy((void *)0x0801F000, b, 2048); else memcpy(b, (void *)0x0801F000, 2048); }
int sim_log(char *o, double *t) { for (int i = 0; i < nlog; i++) { memcpy(o + 80 * i, logs[i], 80); t[i] = logt[i]; } return nlog; }

typedef struct {        /* what to run (all doubles, see test_heat_sim.py) */
    double ch, start, set, hours, test, kind, trip, back, jit, seed, level, scale, noise, lid_at, lid_len, lid_rate, load_at, load_c,
           fan_off_at, fan_len, stuck_at, stuck_c, practice_at, cut_at, other_at, temp_at, key_at, writes, erase_at;
} job;
typedef struct { double maxair, maxtn, maxcore, endair, endt; int cutouts, found, a, b, stop, word, answer, heating; } result;

static void power_on(int level)
{
    memset((void *)0x20000000, 0, 0x3000); memset((void *)0x40010000, 0, 0x4000);
    *(uint32_t *)0x40013800 = 0xC0; *(uint8_t *)0x080010AC = (uint8_t)level; *(uint8_t *)0x20000534 = 6;
    for (int c = 0; c < 2; c++) { *(uint8_t *)(uintptr_t)(0x2000074Du + 5 * c) = 4; *(uint32_t *)(uintptr_t)(0x20000174u + 4 * c) = 0x20002800u + 0x80 * c; }
}
/* kind of cutout: 0 never, 1 by the heater's inside, 2 by the sensor's reading */
int sim_run(const double *pp, const job *j, result *r, double *tr, int ntr)
{
    const P_t p = *(const P_t *)pp; const int ch = (int)j->ch; const long N = (long)(j->hours * 36000);
    X_t x = {j->start, j->start, j->start, j->start, j->start, j->start, j->start};
    cc2_t st; double q[64] = {0}, nz = 0, tp; int nq = (int)lround(p.d / 0.1), off = 0, k = 0, was = 0, cs = 0; uint32_t ms = 3000, last = 0, mine = 0xFFFFFFFFu;
    if (sim_init()) return -1;
    if (nq > 63) nq = 63;
    nlog = 0; memset(r, 0, sizeof *r); memset(&st, 0, sizeof st); power_on((int)j->level); srand((unsigned)j->seed);
    if (j->writes >= 0) flash_left = (int)j->writes; else flash_left = 1 << 30;
    tp = j->trip + j->jit * (2.0 * rand() / RAND_MAX - 1);
    for (long i = 0; i < N; i++) {
        T = i * 0.1; MS = ms += 100;
        double u = nq ? q[0] : PWM(ch) / 800.0;
        for (int n = 0; n < nq - 1; n++) q[n] = q[n + 1];
        if (nq) q[nq - 1] = PWM(ch) / 800.0;
        double v = j->kind == 1 ? x.c : x.n;
        if (j->kind && !off && v >= tp) { off = 1; r->cutouts++; }
        else if (off && v < tp - j->back) { off = 0; tp = j->trip + j->jit * (2.0 * rand() / RAND_MAX - 1); }
        if (j->load_at > 0 && i == (long)(j->load_at * 10)) { x.m += (j->load_c - x.m) * 0.6; x.a += (j->load_c - x.a) * 0.4; }      /* cold spools put in */
        pstep(&x, &p, off ? 0 : u, 0.1, j->lid_at > 0 && T >= j->lid_at && T < j->lid_at + j->lid_len ? j->lid_rate : 0);
        if (i % 10 == 0) nz = j->noise * (2.0 * rand() / RAND_MAX - 1);
        for (int c = 0; c < 2; c++) {
            double a = c == ch ? x.s : 22, h = c == ch ? x.n + nz : 22;
            if (c == ch && j->stuck_at > 0 && T >= j->stuck_at) h = j->stuck_c;
            NTC[c] = (int16_t)lround(h * 10);
            double raw = (a + 50) / 200 * 1048576; uint32_t w = raw < 0 ? 0 : raw > 1048575 ? 1048575 : (uint32_t)raw; volatile uint8_t *b = AHT(c);
            b[0] = (uint8_t)(w >> 16); b[1] = (uint8_t)(w >> 8); b[2] = (uint8_t)w; READING(c) = (int)floor(a * j->scale * 10);
        }
        if (i == 5) {
            GPIOB_OCTL |= 1u << ch;
            if (j->test) { r->answer = heat_cmd(ch, 1, 4321); if (r->answer) break; } else { TGT[ch] = (uint8_t)j->set; CNT[ch] = 500000; }
        }
        if (j->fan_off_at > 0 && T >= j->fan_off_at) { if (T < j->fan_off_at + j->fan_len) GPIOB_OCTL &= ~(1u << ch); else GPIOB_OCTL |= 1u << ch; }
        if (j->practice_at > 0 && i == (long)(j->practice_at * 10)) heat_cmd(ch, 3, 0);
        if (j->cut_at > 0 && T >= j->cut_at) break;                                             /* mains power gone */
        if (j->other_at > 0 && i == (long)(j->other_at * 10)) TGT[1 - ch] = 60;
        if (j->temp_at > 0 && i == (long)(j->temp_at * 10)) TGT[ch] = 60;
        if (j->key_at > 0 && i == (long)(j->key_at * 10)) KEYS = 2u;
        if (j->erase_at > 0 && i == (long)(j->erase_at * 10)) memset((void *)0x0801F000, 0xFF, 2048);      /* what a calibration save does first */
        if (TGT[ch] && ++cs >= 10) { cs = 0; if (CNT[ch] && !--CNT[ch]) TGT[ch] = 0; }                  /* the dryer's timer */
        if (i % 20 == 0 && TGT[ch]) {
            if (!fan_on(ch)) { st.u = 0; mine = 0xFFFFFFFFu; guard_pwm(ch, 0); }
            else {
                int init = ms - last > 5000 || DUTY50[ch] != mine; uint32_t w = DUTY50[ch];
                if (init) st.u = w > 800 ? 1.0f : (float)w / 800.0f;
                last = ms;
                float o = cc2_core(&st, (float)READING(ch) * 0.1f, (float)NTC[ch] * 0.1f, (float)(TGT[ch] - 2), init, (float)guard_limit(ch), own_limit(ch));
                mine = (uint32_t)(o * 800.0f + 0.5f); guard_pwm(ch, mine);
            }
        }
        if (!TGT[ch] && PWM(ch)) guard_pwm(ch, 0);
        guard_tick(); guard_keys();
        KEYS = 0;
        if (GPIOB_BOP & 3) { GPIOB_OCTL |= GPIOB_BOP & 3; GPIOB_BOP = 0; }
        if (FANCNT[ch] && i % 10 == 0) FANCNT[ch]--;
        if (x.s > r->maxair) r->maxair = x.s;
        if (x.n > r->maxtn) r->maxtn = x.n;
        if (x.c > r->maxcore) r->maxcore = x.c;
        if (tr && i % 20 == 0 && k < ntr) { tr[4 * k] = x.s; tr[4 * k + 1] = x.n; tr[4 * k + 2] = DUTY50[ch] / 8.0; tr[4 * k + 3] = own_limit(ch); k++; }
        if (TGT[ch]) was = 1;
        else if (was) { r->endt = T; for (int e = 0; e < 5; e++) { MS = ms += 100; guard_tick(); guard_keys(); } break; }
    }
    r->endair = x.s; r->a = HT->c[ch].a; r->b = HT->c[ch].b; r->stop = GD->c[ch].stop; r->word = HT->st == HT_RESULT ? HT->word : 0; r->found = HT->c[ch].cuts; r->heating = TGT[ch];
    return k;
}
