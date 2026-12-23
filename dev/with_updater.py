# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Run a whole-firmware test script on the build with the J26 updater: the updater goes on last, as in step 4,
and the chip powers on through it with random memory contents before the program starts (updchip.Chip).
python with_updater.py test_edge.py [test names]        Needs DFK_FACTORY (see README.txt)."""
import os, runpy, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import harness, j26updater, updchip
BOOTS = []
def board(image, tL=25.0, tR=25.0, rhL=40, rhR=40, heat=28):
    img = bytearray(image)
    if bytes(img[j26updater.CODE_OFF:][:4]) == j26updater.CODE[:4]: img[4:8] = struct.pack('<I', j26updater.OUR_START)      # flash of a dryer that ran before: power it on again
    else: j26updater.apply(img, 'TEST')
    c = updchip.Chip(img, seed=len(BOOTS) + 1)
    while not c.app: c.run(5000); assert c.us < 5e6, ('program not started', c.log)
    assert not c.bad and c.starts == 1, (c.bad[:5], c.log)
    b = c.app; b.heatL = b.heatR = heat; s = b.d.sensL, b.d.sensR; s[0].temp_c, s[1].temp_c, s[0].rh, s[1].rh = tL, tR, rhL, rhR
    BOOTS.append(round(c.us / 1000)); return b
harness.Board = board                    # updchip keeps the real one
sys.argv = sys.argv[1:]
try: runpy.run_path(os.path.join(HERE, sys.argv[0]), run_name='__main__')
finally: print('   started through the updater:', BOOTS[:5], 'ms after power-on', flush=True)
