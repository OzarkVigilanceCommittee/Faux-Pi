/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Convection Cooking 3, dryer side. The factory heat-control calls (0x08000F24 left,
 * 0x08000F74 right) are branched to cc2_left / cc2_right, the first two words of the code. */
#include "cc2_core.h"
#include "../guard/heat.h"       /* safety stops: heater limit test, this dryer's own limits */

#define RAM_STATE 0x20001C00u
#define TICKMS    (*(volatile uint32_t *)0x20000020u)
#define RD_PTR    ((volatile uint32_t *)0x20000174u)   /* -> sensor block, calibrated reading x10 at +0x60 */
#define NTC       ((volatile int16_t *)0x200001CEu)   /* heater NTC x10 */
#define TREG      ((volatile uint8_t *)0x200001C4u)   /* regulation target, setting - 2 */
#define DUTY50    ((volatile uint32_t *)(0x2000056Cu + 0x50u))  /* factory 'last duty' */
#define GPIOB_OCTL (*(volatile uint32_t *)0x40010C0Cu)      /* fan outputs: bit 0 left, bit 1 right */
#define GAP_MS    5000u

typedef int (*chk_fn)(void);
typedef void (*pwm_fn)(uint32_t);

__attribute__((naked, section(".entry"), used)) void cc2_entry(void)
{
    __asm__ volatile(
        "cc2_left:  movs r0, #0\n"
        "           b cc2_run\n"
        "cc2_right: movs r0, #1\n"
        "           b cc2_run\n");
}

__attribute__((used)) void cc2_run(int ch)
{
    chk_fn chk = (chk_fn)(ch ? 0x08001BADu : 0x08001B65u);
    pwm_fn pwm = (pwm_fn)(ch ? 0x08000E1Du : 0x08000D89u);
    if (!chk()) return;
    cc2_t *st = (cc2_t *)(RAM_STATE + 0x40u * (uint32_t)ch);
    if (!((GPIOB_OCTL >> ch) & 1u)) {       /* fan output off: no heat, and start the model afresh when it is back */
        st->u = 0.0f; st->mine = 0xFFFFFFFFu;
        pwm(0);
        return;
    }
    int32_t raw = *(volatile int32_t *)(RD_PTR[ch] + 0x60u);
    float Ts = (float)raw * 0.1f;
    float Tn = (float)NTC[ch] * 0.1f;
    float Tr = (float)TREG[ch];
    uint32_t now = TICKMS;
    uint32_t gap = now - st->last;
    st->last = now;
    int init = (gap > GAP_MS) || (DUTY50[ch] != st->mine);
    if (init) {                             /* take over from the power set by the factory warm-up */
        uint32_t was = DUTY50[ch];
        st->u = was > 800u ? 1.0f : (float)was * (1.0f / 800.0f);
    }
    float u = cc2_core(st, Ts, Tn, Tr, init, (float)guard_limit(ch), own_limit(ch));
    uint32_t duty = (uint32_t)(u * 800.0f + 0.5f);
    st->mine = duty;
    pwm(duty);
}
