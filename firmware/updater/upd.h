/* Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
 * J26 updater (DEV): flash layout, record and wire format. upd_core.c is the logic (the same file
 * runs on the dryer and in the PC tests), upd_hw.c the chip side, upd_host.c the PC side.
 *
 * Flash, 64 pages of 2 KB:
 *   0        never written by the updater: factory vectors + start code, reset vector -> updater
 *   1..28    the dryer's program (0x08000800-0x0800E7FF)
 *   29..56   store: a new build arrives here and is checked before the program is touched
 *   57, 58   records A and B: which program belongs on pages 1..28 (used in turn)
 *   59..61   this updater (0x0801D800-0x0801EFFF), never written by itself
 *   62, 63   calibration points, settings: never touched by the updater */
#ifndef UPD_H
#define UPD_H
#include <stdint.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;

#define PAGE     2048u
#define APP_P    1u
#define APP_N    28u
#define STORE_P  29u
#define REC_A    57u
#define REC_B    58u
#define UPD_P    59u
#define FLASH_SZ 0x20000u
#define UPD_VERSION 2u
#define REC_MAGIC 0x31435246u          /* "FRC1" */

typedef struct {
    u32 magic, seq;
    u32 app_crc;                       /* CRC-32 of pages 1..28 */
    u32 page0_crc;                     /* CRC-32 of page 0 the build was made for */
    char name[32];
    u32 crc;                           /* CRC-32 of everything above */
} rec_t;                               /* 52 bytes */

/* frames, both ways: "FPU" dir type seq len16 payload crc32(type..payload); dir 1 = to the dryer, 2 = back */
#define MAXPAY (PAGE + 4u)
#define KNOCK "UPDATE-FAUXPI-J26"      /* payload of a 'K' frame: the only thing that opens update mode */
#define KNOCK_LEN 17u
enum { E_OK, E_ARG, E_ERASE, E_VERIFY, E_BASE, E_STORE, E_BLANK, E_RECORD, E_COPY, E_NOAPP };

/* provided by upd_hw.c / upd_host.c */
extern const u8 *const flash;                         /* 128 KB, byte 0 = 0x08000000 */
int  hw_erase(u32 page);                              /* 0 = done */
int  hw_word(u32 off, u32 v);                         /* 0 = done */
int  hw_get(void);                                    /* next received byte, or -1 */
void hw_put(u8 b);
u32  hw_ms(void);                                     /* call often: it also counts the time */
void hw_kick(void);
void hw_uid(u8 *p);                                   /* 20 bytes from 0x1FFFF7E0 */
void hw_update_on(void);                              /* watchdog, fans on, screen says UPdAtE */
void hw_fans_off(void);
void hw_show(int bad);
void hw_run_app(void);                                /* clean restart straight into the program */
void hw_leave(void);                                  /* clear RAM, restart through the updater */

void upd_boot(void);
u32  crc32(u32 c, const u8 *p, u32 n);
#endif
