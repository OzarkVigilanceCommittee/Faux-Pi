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
  5. Quick-restart fan edge case: the 5 s fan-off countdown of the last stop is cleared while a chamber runs
     (the on-screen build already did this; the plain per-chamber build didn't).
  6. A setting or target above the build's heat level comes down to it (a setting saved at Extra Crispy
     before a flash at a lower level, or a damaged one; the factory code runs it as saved).
A stop works like the factory's own long-press stop, for that chamber only, and the fan runs on for
2 minutes. The reason blinks on that chamber's screen. AUTO and J26 can't start the chamber again
until a key press (which only clears the message) or a J26 stop. The air readings used here are the
air sensor's own, so calibration can't hide or cause a stop. The factory's E codes, the 140 C cutoff
and the timers are untouched. Nothing is written to flash.

On J26: $FPG,<ms>,<chamber>,<event>,<air x10>,<heater x10>,<power asked %>,<value>
  events: 1 no Air, 2 SEnSor, 3 Hot, 4 no FAn (chamber stopped; value = test limit that was set),
          5 heat held off for 3 s, fan output is off, 6 heat allowed again, 7 message cleared,
          8 heater limit test set to <value> C (0 = back to normal)

Hooks (factory -> patched):
  0x08000D88 / 0x08000E1C  set heater output left / right  ldr, mov       -> b.w guard_pwm
  0x08004732               main loop, every 100 ms          bl 0x0800427C  -> bl  guard_tick
  0x08002218               screen frame send                b.w <any>      -> b.w guard_screen, which
                           then jumps to <any> (factory, on-screen calibration or Always On timer)
Code at 0x0800A000 (area to 0x0800B000), RAM 0x20002000-0x2000211C.
"""
import os, re, sys, struct, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'guard')
sys.path.insert(0, HERE)
import oscal_build as ob
import cc2_build as cb2

CODE, CODE_END = 0x0800A000, 0x0800B000
NEXT = 16                      # code offset of the "screen as before" jump
RAM = 0x20002000
MAGIC = 0x50335346
C0, STRIDE = 16, 88            # per-chamber state; fields used by the J26 commands and tests:
C_HELD, C_STOP, C_LIM = 15, 16, 17
LIM_LO, LIM_HI, LIM_SET, LIM_CUT = 130, 136, 90, 137
STOPS = {1: 'no Air', 2: 'SEnSor', 3: 'Hot', 4: 'no FAn'}
SITES = {0x00D88: ('03490246', 0, False), 0x00E1C: ('03490246', 4, False), 0x04732: ('fff7a3fd', 8, True)}
SCREEN_SITE, SCREEN_ENTRY = 0x02218, 12

def check_header():
    h = open(os.path.join(SRC, 'guard.h')).read()
    for name, v in (('LIM_LO', LIM_LO), ('LIM_HI', LIM_HI), ('LIM_SET', LIM_SET), ('LIM_CUT', LIM_CUT),
                    ('GUARD_RAM', RAM), ('GUARD_MAGIC', MAGIC)):
        got = int(re.search(r'#define %s\s+(\w+?)u?\s' % name, h).group(1), 0)
        assert got == v, (name, got, v)

def assemble():
    """(code, {file offset: (factory bytes, patched bytes)}) without the screen site."""
    check_header()
    if not shutil.which('arm-none-eabi-gcc'): raise SystemExit('arm-none-eabi-gcc not found (apt install gcc-arm-none-eabi)')
    run = lambda c: subprocess.run(c, cwd=SRC, check=True)
    chk = ('#include <stddef.h>\n#include "guard.h"\n_Static_assert(sizeof(guard_ch) == %d && offsetof(guard_t, c) == %d && offsetof(guard_ch, held) == %d '
           '&& offsetof(guard_ch, stop) == %d && offsetof(guard_ch, lim) == %d && sizeof(guard_t) <= 0x120, "layout");\n'
           % (STRIDE, C0, C_HELD, C_STOP, C_LIM))
    subprocess.run(['arm-none-eabi-gcc', *cb2.CF, '-I', '.', '-fsyntax-only', '-x', 'c', '-'], cwd=SRC, check=True, input=chk, text=True)
    run(['arm-none-eabi-gcc', *cb2.CF, '-c', 'guard_fw.c', '-o', 'guard_fw.o'])
    run(['arm-none-eabi-ld', '-T', 'guard.ld', 'guard_fw.o', '-o', 'guard_fw.elf'])
    run(['arm-none-eabi-objcopy', '-O', 'binary', 'guard_fw.elf', 'guard_fw.bin'])
    und = subprocess.run(['arm-none-eabi-nm', '-u', 'guard_fw.elf'], cwd=SRC, capture_output=True, text=True).stdout.strip()
    assert not und, 'undefined symbols: ' + und
    code = open(os.path.join(SRC, 'guard_fw.bin'), 'rb').read()
    code += b'\xff' * (-len(code) % 4)
    assert code[NEXT:NEXT + 4] == b'\xff' * 4 and CODE + len(code) <= CODE_END, len(code)
    for k in range(4): assert struct.unpack_from('<H', code, 4 * k)[0] & 0xF800 == 0xF000       # four b.w entries
    sites = {o: (bytes.fromhex(old), ob.enc_branch(0x08000000 + o, CODE + e, link)) for o, (old, e, link) in SITES.items()}
    return code, sites

if __name__ == '__main__':
    code, sites = assemble(); print(len(code), 'bytes', {hex(o): (a.hex(), b.hex()) for o, (a, b) in sites.items()})
