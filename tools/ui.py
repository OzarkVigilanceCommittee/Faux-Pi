# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Colour codes shared by the kit's Python tools."""
import os

if os.name == "nt":
    os.system("")            # turn on colour codes in the Windows console

GREEN, YEL, RED, BOLD, RST = "\033[92m", "\033[93m", "\033[91m", "\033[1m", "\033[0m"
