# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Safety stops (DEV, emulation-tested). Source for tools/safetystops.py.

Runs every 100 ms from the factory's main loop, for each chamber, in both step 4 builds:
  1. No heat while the fan output is off. Every heater write goes through one routine that keeps the
     heater off while that chamber's fan output is off. The heat comes back with the fan. If the fan
     output stays off for 30 s while the chamber runs, the chamber is stopped ("no FAn").
  2. Heat off when the heater runs near full power while the air gets cooler: average output 85 % or
     more over 2 minutes, and the air sensor down 1.5 C or more over them, 0.5 C or more in the last
     minute, without rising 0.5 C at any point ("no Air": dead or blocked fan, or a lid left open).
     Under 50 C the air must warm up: there, 2 minutes without a rise of 0.5 C is enough. (On the
     developer's dryer, a fan-off start from a cold chamber kept the air reading level.)
  3. Heat off when the heater sensor doesn't follow the heater: for 30 s it shows less than 15 % of
     the rise above the air that the power should have given, counted with the real heater's own
     curve of heat against power ("SEnSor": loose or stuck sensor).
     The E2 check only covers readings under 45 C (35 C in this kit), after 2 minutes.
  4. Heater limit test (J26 /elemlimit, 130 to 136 C): at 137 C the chamber is stopped ("Hot"), so
     the factory's 140 C cutoff (E1) isn't reached, and the power goes off sooner if the heater climbs
     so fast that it would pass 137 C within 4 s. The test limit only counts at settings of 90 C
     and up, is never saved, and is gone when the chamber stops or the dryer restarts.
  4b. Heater limit map (J26 /power, 15 to 100 %): a running chamber gets exactly that power, to measure how
     much the heater can take at each chamber temperature. Rules 1 to 4 all stay in force. It ends by itself
     at 135 C, 2 C under the setting (where the normal control regulates), when the setting goes under 90 C and
     60 s after the last command, so a laptop that goes quiet never leaves it on. Never saved.
  5. Quick-restart fan edge case: the 5 s fan-off countdown of the last stop is cleared while a chamber runs
     (the on-screen build already did this; the plain per-chamber build didn't).
  6. A setting or target above the build's heat level comes down to it (a setting saved at Extra Crispy
     before a flash at a lower level, or a damaged one; the factory code runs it as saved).
  7. Heater watch: some dryers' heaters switch themselves off for about a minute near 100 C, without an E code.
     When that happens during a normal run (heater 5 C down in 24 s, or 2.5 C at 55 % power or more, although
     the power was on and neither less power nor the air explains it), this chamber's own heater limit goes 5 C under that point. Two
     limits per chamber, for heating hard and for holding, 100 to 130 C, only ever lowered, saved at once.
  8. Heater test (screen: UP+DOWN 2 s, DOWN, SET twice; or J26 /heatertest): one empty chamber under 50 C is
     heated to the build's heat level with the normal control and those limits found anew. Done after 20 minutes
     at temperature without a cutout, at most 2.5 hours, any key ends it. Then the chamber goes off and its own
     setting is back. Rules 1 to 7 stay in force. If the heater reading doesn't move for 10 minutes in the
     test, the heat is held off for half a minute; if it still doesn't move: "SEnSor".
  9. One-chamber fault stop: the factory records E1 to E5 for each chamber and switches off that chamber's heater,
     then its fault screen switches both chambers off. Now only the chamber with the fault stops ("L E1" or "r E1"
     blinks whichever chamber is selected) and the other goes on. Both still stop when both have a fault, on a code
     this kit doesn't know, and when a heater is still at 135 C two minutes after its power went off (event 18).
     The faulty chamber's fan runs on for 2 minutes, longer while its heater is over 100 C. E1 to E3 stay until the
     dryer is unplugged, as in the factory firmware; E4 and E5 go once the sensor reads again, and then a key press.
A stop works like the factory's own long-press stop, for that chamber only, and the fan runs on for
2 minutes. The reason blinks on that chamber's screen. AUTO and J26 can't start the chamber again
until a key press (which only clears the message) or a J26 stop. The air readings used here are the
air sensor's own, so calibration can't hide or cause a stop. How the factory
finds its E codes, the 140 C cutoff and the timers are untouched. Only the heater limits are written to flash: 16-byte
records with a checksum in the second half of the calibration points page (0x0801F400), points kept.

On J26: $FPG,<ms>,<chamber>,<event>,<air x10>,<heater x10>,<power asked %>,<value>
  events: 1 no Air, 2 SEnSor, 3 Hot, 4 no FAn (chamber stopped; value = test limit that was set),
          5 heat held off for 3 s, fan output is off, 6 heat allowed again, 7 message cleared,
          8 heater limit test set to <value> C (0 = back to normal), 9 fixed power <value> % (heater limit map),
          10 fixed power over: 1 heater at 135 C, 2 setting reached, 3 the laptop went quiet, 4 chamber stopped or
          set under 90 C, 5 ended by command
          11 a heater switched itself off at <value/10> C, 12 own limits now <value>: heating hard x 1000 + holding,
          13 heater test started (heat level), 14 test over: 1 passed, 2 holds less than the level, 3 stopped, 4 2.5 hours, 5 safety stop or
          E code, 6 the other chamber was started, 15 the most it held in C, 16 the limits couldn't be saved,
          17 the dryer's own E<value> stopped this chamber only, 18 its heater stayed hot without power: both off

Hooks (factory -> patched):
  0x08000D88 / 0x08000E1C  set heater output left / right  ldr, mov       -> b.w guard_pwm
  0x08004732               main loop, every 100 ms          bl 0x0800427C  -> bl  guard_tick
  0x08004752               main loop, right after it        bl <any>       -> bl  guard_keys, which then
                           jumps to <any> (factory or on-screen calibration): keys during the heater test
  0x08001C3E               fault screen: fault bits         ldr, ldrh      -> bl  guard_fault (0 = no fault for both)
  0x08002218               screen frame send                b.w <any>      -> b.w guard_screen, which
                           then jumps to <any> (factory, on-screen calibration or Always On timer)
Code at 0x0800A000 (area to 0x0800B000), RAM 0x20002000-0x2000211F and, for 7 and 8, 0x20002200-0x2000246F.
"""
import os, re, sys, struct, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'firmware', 'guard')
sys.path.insert(0, HERE)
import oscal_build as ob
import cc2_build as cb2

CODE, CODE_END = 0x0800A000, 0x0800B000
PARTS = {'part1': (0x08009000, 0x800), 'part2': (0x0800E000, 0x800)}      # heater watch and heater test: two more blocks of the same code
HEAT_CMD = 20                  # code offset of the entry the J26 command H calls
KEYS_ENTRY, KEYS_NEXT = 24, 28 # the same two for the key hook: our entry, and the "keys as before" jump
KEYS_SITE = 0x04752
NEXT = 16                      # code offset of the "screen as before" jump
RAM = 0x20002000
MAGIC = 0x50335346
C0, STRIDE = 16, 88            # per-chamber state; fields used by the J26 commands and tests:
C_HELD, C_STOP, C_LIM = 15, 16, 17
STOP_E1 = 5                    # stop codes 5 to 9: the dryer's own E1 to E5 on that chamber
LIM_LO, LIM_HI, LIM_SET, LIM_CUT = 130, 136, 90, 137
C_FIX, FIX_LEFT = 19, 12       # heater limit map: fixed power % (per chamber), ticks left (2 x 16 bit, from RAM)
FIX_LO, FIX_END, FIX_TICKS = 15, 135, 600
HEAT = 0x20002200              # heater watch and test (heat.h): saved record, test state, answer to the J26 command
H_SAVED, H_ST, H_ANS = 512, 532, 604
REC_FL, REC_SLOTS, REC_MAGIC, OWN_TOP, OWN_MIN = 0x0801F400, 64, 0x314C5448, 130, 100
STOPS = {1: 'no Air', 2: 'SEnSor', 3: 'Hot', 4: 'no FAn', 5: 'E1', 6: 'E2', 7: 'E3', 8: 'E4', 9: 'E5'}
SITES = {0x00D88: ('03490246', 0, False), 0x00E1C: ('03490246', 4, False), 0x04732: ('fff7a3fd', 8, True),
         0x01C3E: ('30680088', 32, True)}
FAULT_SITE = 0x01C3E           # not in V8.14.dev
SCREEN_SITE, SCREEN_ENTRY = 0x02218, 12

def check_header():
    h = open(os.path.join(SRC, 'guard.h')).read()
    for name, v in (('LIM_LO', LIM_LO), ('LIM_HI', LIM_HI), ('LIM_SET', LIM_SET), ('LIM_CUT', LIM_CUT), ('FIX_LO', FIX_LO), ('FIX_END', FIX_END), ('FIX_TICKS', FIX_TICKS),
                    ('GUARD_RAM', RAM), ('GUARD_MAGIC', MAGIC)):
        got = int(re.search(r'#define %s\s+(\w+?)u?\s' % name, h).group(1), 0)
        assert got == v, (name, got, v)

def assemble():
    """(code, {address: code of the other blocks}, {file offset: (factory bytes, patched bytes)}) without the screen site."""
    check_header()
    if not shutil.which('arm-none-eabi-gcc'): raise SystemExit('arm-none-eabi-gcc not found (apt install gcc-arm-none-eabi)')
    run = lambda c: subprocess.run(c, cwd=SRC, check=True)
    chk = ('#include <stddef.h>\n#include "heat.h"\n_Static_assert(sizeof(guard_ch) == %d && offsetof(guard_t, c) == %d && offsetof(guard_ch, held) == %d '
           '&& offsetof(guard_ch, stop) == %d && offsetof(guard_ch, lim) == %d && offsetof(guard_ch, fix) == %d && offsetof(guard_t, fix_left) == %d && sizeof(guard_t) <= 0x120 && sizeof(heat_ch) == 256 && offsetof(heat_t, saved) == %d && offsetof(heat_t, st) == %d && offsetof(heat_t, ans) == %d '
           '&& HEAT_RAM == %du && sizeof(heat_t) <= 0x400, "layout");\n'
           % (STRIDE, C0, C_HELD, C_STOP, C_LIM, C_FIX, FIX_LEFT, H_SAVED, H_ST, H_ANS, HEAT))
    subprocess.run(['arm-none-eabi-gcc', *cb2.CF, '-I', '.', '-fsyntax-only', '-x', 'c', '-'], cwd=SRC, check=True, input=chk, text=True)
    run(['arm-none-eabi-gcc', *cb2.CF, '-c', 'guard_fw.c', '-o', 'guard_fw.o'])
    run(['arm-none-eabi-ld', '-T', 'guard.ld', 'guard_fw.o', '-o', 'guard_fw.elf'])
    def block(sec):
        run(['arm-none-eabi-objcopy', '-O', 'binary', '--only-section=' + sec, 'guard_fw.elf', 'guard_fw.bin'])
        return open(os.path.join(SRC, 'guard_fw.bin'), 'rb').read()
    und = subprocess.run(['arm-none-eabi-nm', '-u', 'guard_fw.elf'], cwd=SRC, capture_output=True, text=True).stdout.strip()
    assert not und, 'undefined symbols: ' + und
    code = block('.text')
    parts = {a: block('.' + k) for k, (a, n) in PARTS.items()}
    for k, (a, n) in PARTS.items(): assert 0 < len(parts[a]) <= n, (k, len(parts[a]))
    code += b'\xff' * (-len(code) % 4)
    assert code[NEXT:NEXT + 4] == code[KEYS_NEXT:KEYS_NEXT + 4] == b'\xff' * 4 and CODE + len(code) <= CODE_END, len(code)
    for k in (0, 1, 2, 3, HEAT_CMD // 4, KEYS_ENTRY // 4, 8): assert struct.unpack_from('<H', code, 4 * k)[0] & 0xF800 == 0xF000       # the b.w entries
    sites = {o: (bytes.fromhex(old), ob.enc_branch(0x08000000 + o, CODE + e, link)) for o, (old, e, link) in SITES.items()}
    return code, parts, sites

if __name__ == '__main__':
    code, parts, sites = assemble(); print(len(code), 'bytes +', {hex(a): len(b) for a, b in parts.items()}, {hex(o): (a.hex(), b.hex()) for o, (a, b) in sites.items()})
