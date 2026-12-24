# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Builds firmware/updater/ (needs arm-none-eabi-gcc) and writes it into tools/j26updater.py.
python gen_updater_module.py"""
import os, re, struct, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, '..', 'firmware', 'updater')
OUT = os.path.join(HERE, '..', 'tools', 'j26updater.py')
BASE, ROOM = 0x0801D800, 0x1800

def build():
    subprocess.run(['arm-none-eabi-gcc', '-mcpu=cortex-m4', '-mthumb', '-mfloat-abi=soft', '-Os', '-ffreestanding', '-nostdlib',
                    '-fno-common', '-fno-builtin', '-Wall', '-Wextra', '-Werror', '-T', 'upd.ld', 'upd_hw.c', 'upd_core.c', '-o', 'upd.elf', '-lgcc'], cwd=SRC, check=True)
    nm = subprocess.run(['arm-none-eabi-nm', 'upd.elf'], cwd=SRC, check=True, capture_output=True, text=True).stdout
    sym = {l.split()[2]: int(l.split()[0], 16) for l in nm.splitlines() if len(l.split()) == 3}
    assert sym['head'] == BASE and sym['upd_entry'] == BASE + 16
    subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', 'upd.elf', 'upd.bin'], cwd=SRC, check=True)
    code = open(os.path.join(SRC, 'upd.bin'), 'rb').read(); code += b'\xff' * (-len(code) % 4)
    for f in ('upd.elf', 'upd.bin'): os.remove(os.path.join(SRC, f))
    assert len(code) <= ROOM and struct.unpack_from('<4I', code)[2:] == (0xFFFFFFFF, 0xFFFFFFFF)
    return code

if __name__ == '__main__':
    code = build(); s = open(OUT, encoding='utf-8').read(); h = code.hex()
    body = '\n'.join('    "%s"' % h[i:i + 100] for i in range(0, len(h), 100))
    s, n = re.subn(r'CODE = bytes\.fromhex\(\n.*?\n\)', lambda m: 'CODE = bytes.fromhex(\n%s\n)' % body, s, count=1, flags=re.S); assert n == 1
    open(OUT, 'w', encoding='utf-8', newline='\n').write(s); print(len(code), 'bytes')
