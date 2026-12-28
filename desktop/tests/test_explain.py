"""Plain-English outcomes: the right cause, and never a wrong claim about the dryer's state."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))
from explain import explain, SAFE
W = "  Writing, then reading it back to check every byte...\n"
C = [ # job, code, output, words in 'what', dryer safe?, recognized
 ("test","no_chip","STLink error (9): Get IDCODE error","swapped wire",True,True),
 ("test","no_chip","E Error probing AP#0: Memory transfer fault (STLink error (21): DP fault)\nNo cores were discovered!","weak 3.3V",True,True),   # 2026-11-15
 ("backup","unsteady","","two different answers",True,True),
 ("flash","write_failed",W+"Error: memory transfer failed","dropping out",False,True),
 ("flash","write_failed",W+"Read-back didn't match the file. VERIFY FAILED","loose wire",False,True),
 ("flash","no_probe","","No ST-Link",True,True),
 ("flash","no_probe",W+"No connected debug probes","lost the ST-Link",False,True),
 ("flash","write_failed",W+"USB Error: [Errno 19] No such device","lost contact",False,True),
 ("flash","write_failed",W+"zorp 0x55","doesn't recognize",False,False),
 ("backup","read_failed","[Errno 13] Access denied (insufficient permissions)","Another program",True,True),
 ("backup","read_failed","using an unsupported, older firmware version. ","too old",True,True),
 ("backup","different","","isn't the version",True,True),
 ("flash","timeout",W,"several minutes",False,True),
 ("j26update","j26_failed","The left chamber is running. Nothing was changed.","still running",True,True),
 ("j26update","j26_failed","Updater answered: version 1\nThe dryer stopped answering.","stopped answering",False,True),
 ("restore","internal","","doesn't recognize",True,False)]
bad = 0
for job, code, out, words, safe, known in C:
    x = explain(job, code, out, ok=False)
    good = words in x["what"] and x["dryer"].startswith(SAFE) == safe and x["known"] == known and x["steps"]
    bad += not good; print("PASS" if good else "FAIL", job, code, words, "" if good else x)
x = explain("backup", "different", "", ok=False, newer=True); print("PASS" if "newer factory" in x["what"] else "FAIL", "newer factory firmware")
sys.exit(bad)
