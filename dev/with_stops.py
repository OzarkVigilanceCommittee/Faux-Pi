# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Run an older test script with the safety stops added to every image it builds.
python with_stops.py test_anneal.py [test names]        Needs DFK_FACTORY (see README.txt)."""
import os, runpy, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, aotimer, safetystops
_oscal, _ao = mkimg.oscal, aotimer.apply
def oscal(*a, **k): img = bytearray(_oscal(*a, **k)); safetystops.apply(img); return img
def ao(img, *a, **k): r = _ao(img, *a, **k); safetystops.apply(img); return r
mkimg.oscal, aotimer.apply = oscal, ao
sys.argv = sys.argv[1:]
runpy.run_path(os.path.join(HERE, sys.argv[0]), run_name='__main__')
