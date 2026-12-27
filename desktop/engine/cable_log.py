"""Runs the kit's J26 log tool with a way to stop it on Windows, where the app can't send Ctrl+C.

  python cable_log.py <path to fauxpi_bridge.py> <its arguments>
Everything typed goes to the tool. A line with only \\x03, or the end of input (the app was closed),
does what Ctrl+C does: the tool closes its files and makes its graphs itself.
"""
import _thread
import os
import runpy
import sys


class Keys:
    def __iter__(self):
        for line in sys.__stdin__:
            if line.strip("\r\n") == "\x03":
                break
            yield line
        _thread.interrupt_main()


if __name__ == "__main__":
    tool = sys.argv[1]
    sys.argv = sys.argv[1:]
    sys.path.insert(0, os.path.dirname(tool))
    sys.stdin = Keys()
    runpy.run_path(tool, run_name="__main__")
