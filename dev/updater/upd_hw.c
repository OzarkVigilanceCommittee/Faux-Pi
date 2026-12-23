/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * J26 updater (DEV), chip side. GD32F303CB, 8 MHz crystal (or the chip's own 8 MHz if that doesn't start),
 * no interrupts, everything polled. SWD stays on. */
#include "upd.h"
#define R32(a) (*(volatile u32 *)(a))
#define RCU_CTL   R32(0x40021000u)
#define RCU_CFG0  R32(0x40021004u)
#define RCU_APB2  R32(0x40021018u)
#define AFIO_PCF0 R32(0x40010004u)
#define PA(o)     R32(0x40010800u + (o))
#define PB(o)     R32(0x40010C00u + (o))
#define US(o)     R32(0x40013800u + (o))
#define FMC(o)    R32(0x40022000u + (o))
#define WDG(o)    R32(0x40003000u + (o))
#define STK(o)    R32(0xE000E010u + (o))
#define AIRCR     R32(0xE000ED0Cu)
#define TOKEN     0x20007FF0u
#define GO        0x474F2121u

const u8 *const flash = (const u8 *)0x08000000u;
static u32 ms;

/* +0 name, +4 version, +8 the factory start address (step 4 fills it in), +12 spare, +16 start */
__attribute__((section(".head"), used)) const volatile u32 head[4] = { 0x44505546u, UPD_VERSION, 0xFFFFFFFFu, 0xFFFFFFFFu };

/* The chip starts here (reset vector). A restart made by hw_run_app goes straight to the program, with
 * every register as the chip's own reset left it. The mark is cleared first, so it works once. */
__attribute__((naked, section(".entry"), used)) void upd_entry(void)
{
    __asm volatile(
        "ldr r0, =0x20007FF0\n ldr r1, [r0]\n ldr r2, [r0, #4]\n"
        "ldr r3, =0x474F2121\n cmp r1, r3\n bne 1f\n"
        "mvn r3, r3\n cmp r2, r3\n bne 1f\n"
        "movs r1, #0\n str r1, [r0]\n str r1, [r0, #4]\n"
        "ldr r0, =head\n ldr r1, [r0, #8]\n bx r1\n"
        "1: ldr r0, =0x20007FE0\n mov sp, r0\n bl hw_start\n b .\n .ltorg\n");
}

static void restart(void) { __asm volatile("dsb"); AIRCR = 0x05FA0004u; __asm volatile("dsb"); for (;;) ; }

__attribute__((used)) void hw_start(void)
{
    extern u8 _bss[], _ebss[]; u8 *b; u32 i;
    /* heater outputs PA9 / PA10 low before anything else */
    RCU_APB2 |= 1u | 1u << 2 | 1u << 3 | 1u << 14;
    (void)RCU_APB2;
    PA(0x14) = 3u << 9;
    PA(0x04) = (PA(0x04) & ~0xFF0u) | 0x220u;
    for (b = _bss; b < _ebss; b++) *b = 0;
    RCU_CTL |= 1u << 16;
    for (i = 0; i < 40000u && !(RCU_CTL & 1u << 17); i++) ;
    if (RCU_CTL & 1u << 17) { RCU_CFG0 = (RCU_CFG0 & ~3u) | 1u; for (i = 0; i < 1000u && (RCU_CFG0 & 12u) != 4u; i++) ; }
    /* J26: PB6 transmit, PB7 receive (pulled up, so an empty connector stays quiet) */
    AFIO_PCF0 = 1u << 2;
    PB(0x10) = 1u << 6 | 1u << 7;
    PB(0x00) = (PB(0x00) & 0x00FFFFFFu) | 0x8A000000u;
    US(0x08) = 69;                                             /* 8 MHz / 115200 */
    US(0x0C) = 1u << 13 | 1u << 3 | 1u << 2;
    STK(4) = 7999; STK(8) = 0; STK(0) = 5;
    upd_boot();
    restart();
}

u32 hw_ms(void) { if (STK(0) & 1u << 16) ms++; return ms; }
int hw_get(void) { return US(0) & 1u << 5 ? (int)(US(4) & 0xFF) : -1; }
void hw_put(u8 b)
{
    u32 i;
    for (i = 0; i < 20000u && !(US(0) & 1u << 7); i++) ;
    US(4) = b;
}
void hw_kick(void) { WDG(0) = 0xAAAAu; }
void hw_uid(u8 *p) { u32 i; for (i = 0; i < 20; i++) p[i] = ((const volatile u8 *)0x1FFFF7E0u)[i]; }

static int fmc_wait(void)
{
    u32 i, s;
    for (i = 0; i < 4000000u; i++) if (!(FMC(0x0C) & 1u)) break;
    s = FMC(0x0C); FMC(0x0C) = 0x34u;
    return s & 0x15u ? 1 : 0;
}
static void fmc_open(void) { if (FMC(0x10) & 0x80u) { FMC(4) = 0x45670123u; FMC(4) = 0xCDEF89ABu; } FMC(0x0C) = 0x34u; }
int hw_erase(u32 page)
{
    int e;
    if (page < APP_P || page > REC_B) return 1;
    fmc_open(); fmc_wait();
    FMC(0x10) |= 2u; FMC(0x14) = 0x08000000u + page * PAGE; FMC(0x10) |= 0x40u;
    e = fmc_wait();
    FMC(0x10) &= ~2u; FMC(0x10) |= 0x80u;
    return e;
}
int hw_word(u32 off, u32 v)
{
    int e;
    if (off < APP_P * PAGE || off >= (REC_B + 1u) * PAGE) return 1;
    fmc_open(); FMC(0x10) |= 1u;
    *(volatile u32 *)(0x08000000u + off) = v;
    e = fmc_wait();
    FMC(0x10) &= ~1u; FMC(0x10) |= 0x80u;
    return e;
}

/* screen: the same two wires and start commands the factory uses; answers aren't checked */
static void nap(void) { volatile u32 i; for (i = 0; i < 4; i++) ; }
static void scl(int v) { PB(v ? 0x10 : 0x14) = 1u << 10; nap(); }
static void sda(int v) { PB(v ? 0x10 : 0x14) = 1u << 11; nap(); }
static void lcd_byte(u8 b)
{
    u32 i;
    for (i = 0; i < 8; i++, b = (u8)(b << 1)) { sda(b & 0x80); scl(1); scl(0); }
    PB(4) = (PB(4) & ~0xF000u) | 0x8000u; PB(0x10) = 1u << 11; nap(); scl(1); scl(0);      /* answer bit */
    PB(4) = (PB(4) & ~0xF000u) | 0x2000u;
}
static void lcd(const u8 *p, u32 n)
{
    sda(1); scl(1); sda(0); scl(0);
    lcd_byte(0x7E);
    while (n--) lcd_byte(*p++);
    sda(0); scl(1); sda(1);
}
void hw_show(int bad)
{
    static const u8 word[2][6] = { { 0x7A, 0xCE, 0x76, 0xEE, 0x1E, 0x9E }, { 0x7A, 0xCE, 0x76, 0x9E, 0x06, 0x06 } };   /* UPdAtE, UPdErr */
    static const u8 cmd[3] = { 0x9C, 0xC0, 0x72 };
    u8 f[21]; u32 i, t;
    if ((PA(0) & 0xF000000u) != 0x3000000u) {                  /* PA6: the screen stays black without it (the factory turns it on first) */
        PA(0x10) = 1u << 6; PA(0) = (PA(0) & ~0xF000000u) | 0x3000000u;
        for (t = hw_ms(); hw_ms() - t < 20u; ) hw_kick();
    }
    PB(0x10) = 3u << 10; PB(4) = (PB(4) & ~0xFF00u) | 0x2200u;
    for (i = 0; i < 3; i++) lcd(cmd + i, 1);
    for (i = 0; i < 21; i++) f[i] = i < 15 ? 0 : word[bad ? 1 : 0][i - 15];
    lcd(f, 21);
}
void hw_update_on(void)
{
    u32 i;
    WDG(0) = 0xCCCCu; WDG(0) = 0x5555u; WDG(4) = 4; WDG(8) = 0xFFF;       /* about 6.5 s */
    for (i = 0; i < 40000u && WDG(0x0C); i++) ;
    hw_kick();
    PB(0x10) = 3u; PB(0) = (PB(0) & ~0xFFu) | 0x22u;                      /* both fans on */
}
void hw_fans_off(void) { PB(0x14) = 3u; }

static void tx_done(void) { u32 i; for (i = 0; i < 20000u && !(US(0) & 1u << 6); i++) ; }
void hw_run_app(void)
{
    if (head[2] < 0x08000001u || head[2] > 0x080007FFu) return;           /* step 4 didn't fill it in */
    tx_done();
    R32(TOKEN) = GO; R32(TOKEN + 4) = ~GO;
    restart();
}
/* old and new builds may read the same RAM differently: hand over a blank one, as after a power-up */
__attribute__((naked)) static void wipe_restart(void)
{
    __asm volatile(
        "ldr r0, =0x20000000\n ldr r1, =0x20008000\n movs r2, #0\n"
        "1: str r2, [r0], #4\n cmp r0, r1\n blo 1b\n"
        "dsb\n ldr r0, =0xE000ED0C\n ldr r1, =0x05FA0004\n str r1, [r0]\n dsb\n b .\n .ltorg\n");
}
void hw_leave(void) { tx_done(); wipe_restart(); }
