# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Step 3 and a chip left part-written by a flash that stopped (tools/check_backup.py partly_written).

python test_partial.py      Needs DFK_FACTORY (see README.txt)."""
import os, sys, tempfile, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', 'tools')
sys.path.insert(0, HERE); sys.path.insert(0, TOOLS)
import check_backup as cb

FACT = open(os.environ['DFK_FACTORY'], 'rb').read()
P = cb.PAGE

def mod_image():
    """What a board looks like after a good step 4 of this kit (MY_MOD made by step 3 from the factory dump)."""
    return cb.build_mod_from(FACT)[2]

def step3(dump, others):
    """Run check_backup.py on dump in a new backups folder holding others {name: bytes}. -> (status, output)"""
    d = tempfile.mkdtemp(prefix='fp-partial-')
    try:
        for n, b in others.items():
            open(os.path.join(d, n), 'wb').write(b)
        p = os.path.join(d, 'backup_20261231-235959.bin'); open(p, 'wb').write(dump)
        out = subprocess.run([sys.executable, '-I', os.path.join(TOOLS, 'check_backup.py'), p, d],
                             capture_output=True, text=True).stdout
        return open(os.path.join(d, 'backup_status.txt')).read().strip(), out
    finally:
        shutil.rmtree(d, True)

def blank(img, pages):
    b = bytearray(img)
    for p in pages: b[p * P:(p + 1) * P] = b'\xff' * P
    return bytes(b)

def t_pages_blank_rest_as_before():
    old = mod_image()
    st, out = step3(blank(old, range(4)), {'backup_20261219-222917.bin': old})
    assert st == 'ALREADY_MOD' and 'PART-WRITTEN' in out and '4 of its' in out, (st, out)

def t_factory_board_part_written():
    st, out = step3(blank(FACT, (0, 1, 7)), {'backup_20261125-223703.bin': FACT})
    assert st in ('STOCK_MATCH', 'SETTINGS_ONLY') and 'PART-WRITTEN' in out, (st, out)

def t_half_new_half_old():
    """Pages already written with the new image, some blank, the rest still old."""
    old, new = FACT, mod_image()
    mix = bytearray(blank(old, (2, 3)))
    mix[0:2 * P] = new[0:2 * P]
    st, out = step3(bytes(mix), {'backup_20261125-223703.bin': old, 'MY_MOD_90C.bin': new})
    assert st != 'DIFFERENT' and 'PART-WRITTEN' in out, (st, out)

def t_other_damage_still_stops():
    old = mod_image()
    bad = bytearray(blank(old, range(4))); bad[0x5000] ^= 0x55            # a changed byte outside the blank pages
    st, out = step3(bytes(bad), {'backup_20261219-222917.bin': old})
    assert st == 'DIFFERENT' and 'PART-WRITTEN' not in out, (st, out)

def t_no_earlier_backup_stops():
    st, out = step3(blank(mod_image(), range(4)), {})
    assert st == 'DIFFERENT', (st, out)

def t_good_dump_unchanged():
    old = mod_image()
    st, out = step3(old, {'backup_20261219-222917.bin': old})
    assert st == 'ALREADY_MOD' and 'PART-WRITTEN' not in out, (st, out)

def t_blank_chip_unreadable():
    st, out = step3(b'\xff' * cb.SIZE, {'backup_20261219-222917.bin': mod_image()})
    assert st == 'UNREADABLE', st

def step3_files(dump, others=()):
    """Run step 3 as above. -> (status, exit code, output, {file name: bytes} left in the folder)"""
    d = tempfile.mkdtemp(prefix='fp-backup-')
    try:
        for n, b in dict(others).items(): open(os.path.join(d, n), 'wb').write(b)
        p = os.path.join(d, 'backup_20261231-235959.bin'); open(p, 'wb').write(dump)
        r = subprocess.run([sys.executable, '-I', os.path.join(TOOLS, 'check_backup.py'), p, d], capture_output=True, text=True)
        files = {n: open(os.path.join(d, n), 'rb').read() for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))}
        return files['backup_status.txt'].decode().strip(), r.returncode, r.stdout, files
    finally:
        shutil.rmtree(d, True)

MINE = 'MY_FACTORY_BACKUP.bin'; READ = 'backup_20261231-235959.bin'
def unknown():
    b = bytearray(FACT); b[0x5000] ^= 0x55; return bytes(b)

def t_unknown_is_not_saved_as_factory():
    st, rc, out, f = step3_files(unknown())
    assert st == 'DIFFERENT' and rc == 1, (st, rc, out)
    assert MINE not in f and f[READ] == unknown() and READ in out, (sorted(f), out)

def t_unknown_leaves_earlier_factory_backup():
    st, rc, out, f = step3_files(unknown(), {MINE: FACT})
    assert st == 'DIFFERENT' and rc == 1 and f[MINE] == FACT and "wasn't changed" in out, (st, rc, out)

def t_factory_still_saved():
    st, rc, out, f = step3_files(FACT)
    assert st in ('STOCK_MATCH', 'SETTINGS_ONLY') and rc == 0 and f[MINE] == FACT, (st, rc, out)

def t_known_mod_still_undone():
    st, rc, out, f = step3_files(mod_image())
    assert st == 'ALREADY_MOD' and rc == 0 and cb.recognized(f[MINE]) and not cb.build_mod_from(f[MINE])[0], (st, rc, out)

def t_factory_after_unknown():
    """An unknown read first, the right firmware later: the factory one is the backup."""
    st, rc, out, f = step3_files(FACT, {'backup_20261230-120000.bin': unknown()})
    assert rc == 0 and f[MINE] == FACT, (st, rc, out)

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    import time, traceback
    names = sys.argv[1:] or TESTS; fails = 0
    for n in names:
        t0 = time.time()
        try: globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0))
        except Exception: fails += 1; traceback.print_exc(); print('FAIL', n)
    print('%d/%d passed' % (len(names) - fails, len(names)))
    sys.exit(1 if fails else 0)
