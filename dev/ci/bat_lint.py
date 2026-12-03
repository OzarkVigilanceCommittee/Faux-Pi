# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Finds %VAR% uses inside ( ) blocks in .bat files where the value can hold a ')'.
cmd expands %VAR% before it matches brackets, so KITVER = "V8.7.3.dev (2026-12-03)"
inside a block ends the block early: the line breaks, and so can the rest of the step.
Usage: python bat_lint.py <folder>... ; prints each problem line, exit 1 if any."""
import sys, re, os
RISKY = ("KITVER", "LEVEL", "BOARDLABEL", "CALNOTE")
bad = []
for root in sys.argv[1:]:
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in (".git", ".venv", "third_party")]
        for f in fn:
            if not f.lower().endswith(".bat"): continue
            p = os.path.join(dp, f); depth = 0
            for n, raw in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                line = raw.strip()
                if line.lower().startswith("rem ") or line.startswith("::"): continue
                code = re.sub(r"\^.", "", line)
                if depth > 0 and any(f"%{v}%" in code for v in RISKY):
                    bad.append(f"{p}:{n}: {line[:100]}")
                opens = len(re.findall(r"(?:^|\s|&)\(\s*$|\)\s*else\s*\(\s*$|\bdo\s*\(\s*$|\)\s*\(\s*$", code)) or (1 if code.endswith("(") else 0)
                closes = 1 if code.startswith(")") else 0
                depth = max(0, depth + opens - closes)
print("\n".join(bad) or "none")
sys.exit(1 if bad else 0)
