/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * Safety stops (DEV): RAM state shared by guard_fw.c, Convection Cooking 2 (heater limit test) and
 * the J26 commands (j26cmd_build.py uses the same offsets; guard_build.py checks them). */
#ifndef GUARD_H
#define GUARD_H
#include <stdint.h>

#define GUARD_RAM   0x20002000u     /* free: the firmware's stack starts at 0x20000FB8 and grows down */
#define GUARD_MAGIC 0x50335346u
#define LIM_LO 130                  /* heater limit test (/elemlimit): allowed range, C */
#define LIM_HI 136                  /* hard ceiling */
#define LIM_SET 90                  /* only at settings from here up */
#define LIM_CUT 137                 /* chamber stopped at this heater reading while a test limit or test power is set */
#define FIX_LO 15                   /* heater limit map (/power): fixed power for a running chamber, allowed range, % */
#define FIX_END 135                 /* the fixed power ends at this heater reading ... */
#define FIX_TICKS 600u              /* ... and when the laptop hasn't repeated it for this long (x100 ms) */

enum { STOP_NONE, STOP_AIR, STOP_SENSOR, STOP_HOT, STOP_FAN, STOP_E1 };     /* why a chamber was stopped; STOP_E1 + 0..4: the dryer's own E1 to E5 */
#define NS 13                       /* one sample every 10 s: 13 samples span 2 minutes */

typedef struct {
    float ex;            /*  0 how far the heater should be above the air by now (C), from the power it got */
    uint32_t t10;        /*  4 start of the current 10 s sample (ms) */
    uint32_t pacc;       /*  8 sum of the heater output over it */
    uint16_t pn;         /* 12 */
    uint8_t n;           /* 14 samples kept (0..NS), oldest first */
    uint8_t held;        /* 15 heat held off for 3 s or more (reported on J26): fan output is off */
    uint8_t stop;        /* 16 STOP_... : the chamber stays off until a key press or a J26 stop */
    uint8_t lim;         /* 17 heater limit test: 0 = normal, else LIM_LO..LIM_HI */
    uint8_t lim_told;    /* 18 last limit reported on J26 */
    uint8_t fix;         /* 19 heater limit map: fixed power in %, 0 = normal control */
    uint32_t cold_ms;    /* 20 how long the heater sensor has read far too low */
    uint32_t fan_ms;     /* 24 how long the fan output has been off while the chamber runs */
    uint32_t stop_at;    /* 28 ms */
    int16_t air[NS];     /* 32 air sensor, C x100 */
    uint16_t pw[NS];     /* 58 average heater output, 0..800 */
    int16_t tn1;         /* 84 heater sensor a second ago */
    int16_t rise;        /* 86 its change over that second, C x10 */
} guard_ch;              /* 88 bytes */

typedef struct {
    uint32_t magic, last;
    uint32_t t1;         /* when tn1 / rise were last taken (ms) */
    uint16_t fix_left[2];  /* fixed power: ticks until it ends by itself (the J26 command sets it) */
    guard_ch c[2];       /* +16, +104 */
    uint8_t frame[20];   /* screen copy with the reason on it */
    char tx[68];
    uint8_t fix_told[2];     /* last fixed power reported on J26 */
    uint8_t watch[2];        /* fixed power ended at 135 C: the 137 C stop stays on until the heater is under 130 C */
    uint8_t both, pad[3];    /* a heater stayed hot with its power off after an E code: both chambers stay off */
} guard_t;
#define GD ((volatile guard_t *)GUARD_RAM)

/* the test limit in force for a chamber, or 0 (also 0 for anything out of range) */
static inline uint8_t guard_limit(int ch)
{
    uint8_t l = GD->c[ch].lim;
    return (GD->magic == GUARD_MAGIC && l >= LIM_LO && l <= LIM_HI) ? l : 0;
}
#endif
