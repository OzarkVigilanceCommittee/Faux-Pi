/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * PC build of the same math, for the tests (ctypes): same inputs and steps as cc2_run in cc2_fw.c. */
#include "cc2_core.h"
int cc2_host_duty(cc2_t *st, int32_t rawTs, int16_t rawTn, uint8_t treg, int init, int lim, uint32_t was, float own)
{
    float Ts = (float)rawTs * 0.1f;
    float Tn = (float)rawTn * 0.1f;
    if (init) st->u = was > 800u ? 1.0f : (float)was * (1.0f / 800.0f);
    float u = cc2_core(st, Ts, Tn, (float)treg, init, (float)lim, own);
    uint32_t duty = (uint32_t)(u * 800.0f + 0.5f);
    st->mine = duty;
    return (int)duty;
}
