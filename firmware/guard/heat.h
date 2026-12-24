/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Heater watch and heater test (DEV): RAM state and the saved record, shared by heat_fw.c, Convection Cooking 3
 * (this dryer's own heater limits) and the J26 commands. */
#ifndef HEAT_H
#define HEAT_H
#include <stdint.h>
#include "guard.h"

#define HEAT_RAM  0x20002200u
#define OWN_TOP   130               /* Convection Cooking 3's own heater limit: nothing learned yet */
#define OWN_MIN   100               /* a learned limit never goes under this */
#define HW_N      48                /* samples kept, one every 2 s */
#define HEAT_MAGIC 0x314C5448u      /* 'HTL1' */
#define HEAT_FL   0x0801F400u       /* second half of the calibration points' page (points use 204 bytes from 0x0801F000) */
#define HEAT_SLOTS 64               /* 16 bytes each, used one after the other; the last valid one counts */

typedef struct {
    uint32_t magic;
    uint8_t lim[2][2];              /* per chamber: heater limit (C) while heating hard, while holding */
    uint8_t done[2];                /* heater test: 0 not done with these limits, 1 passed, 2 done, holds less than the heat level */
    uint8_t hold[2];                /* and the temperature the chamber held (C) */
    uint32_t crc;                   /* the factory's CRC over the 12 bytes before it */
} heat_rec;                         /* 16 bytes */

typedef struct {
    int16_t tn[HW_N], air[HW_N];    /*   0 heater sensor, air sensor, C x10, oldest first */
    uint8_t q[HW_N];                /* 192 power given, 0..200 */
    float qs;                       /* 240 the same, average over about 10 s, 0..1 */
    uint32_t found_at;              /* 244 ms of the last cutout found */
    uint16_t off;                   /* 248 practice cutout: ticks of heat held off left */
    uint8_t n;                      /* 250 samples kept */
    uint8_t a, b;                   /* 251 limits in force: heating hard, holding (0 = not loaded yet) */
    uint8_t cuts;                   /* 253 cutouts found in this run */
    int16_t low;                    /* 254 after a cutout: the lowest reading since, until the heater heats again (0 = watching) */
} heat_ch;                          /* 256 bytes */

enum { HT_OFF, HT_MENU, HT_RUN, HT_RESULT, HT_WARM };
typedef struct {
    heat_ch c[2];
    heat_rec saved;                 /* +512 what flash should hold */
    int16_t slot;                   /* +528 where it is, -1 = nowhere */
    uint8_t have, fails;            /* anything to keep; failed writes in a row */
    uint8_t st, ch, word, sets;     /* +532 heater test: state, chamber, result shown, SET presses in the menu */
    uint32_t t0, tkey, near_at;     /* ms: test start; last menu key; at its temperature since (0 = not) */
    uint32_t t2, tmin, still_at;    /* ms: last sample; last minute; heater reading unchanged since */
    uint32_t cut_at;                /* ms: last cutout of this test */
    int16_t mins[16];               /* chamber reading once a minute, C x10 */
    uint8_t nmin, old_a, old_b, held;
    int16_t lo, hi;                 /* range of the heater reading since still_at */
    uint8_t ans[6];                 /* answer to the J26 command */
    uint8_t probe, pad;             /* 1 = heat off for a moment to see the heater reading move */
    uint32_t pts[52];               /* calibration points while their page is rewritten */
} heat_t;
#define HT ((volatile heat_t *)HEAT_RAM)

/* this dryer's own heater limit right now (C): between the two limits, by how hard it is heating */
static inline float own_limit(int ch)
{
    volatile heat_ch *c = &HT->c[ch];
    uint8_t a = c->a, b = c->b;
    if (GD->magic != GUARD_MAGIC || a < OWN_MIN || b < a || b > OWN_TOP) return (float)OWN_TOP;
    float w = (c->qs - 0.4f) * 2.0f;
    if (!(w > 0.0f)) w = 0.0f;
    if (w > 1.0f) w = 1.0f;
    return (float)b - (float)(b - a) * w;
}
#endif
