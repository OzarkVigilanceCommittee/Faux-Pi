"""Runs the kit's J26 log tool for the Mac and Windows apps.

  python cable_log.py <path to fauxpi_bridge.py> <its arguments>
What's typed in the app goes to the tool, one line at a time, if it's a note or one of the commands in
ALLOWED. The kit reads a command as its first word after "/", in any capitals: so does this.
A line with only \\x03, or the end of input (the app was closed), does what Ctrl+C does: the tool closes its
files and makes its graphs itself. (On Windows the app can't send Ctrl+C.)
"""
import _thread
import os
import runpy
import sys

ALLOWED = ("help", "panel", "ping", "status", "start", "stop", "temp", "time", "cal", "caltable", "clearcal", "restart",
           "power", "heatertest")


def refused(line):
    """Why a typed line isn't sent, or None if it may go to the kit's tool."""
    line = line.strip()
    if not line.startswith("/"):
        return None
    word = (line[1:].split() or ["help"])[0].lower()
    if word in ALLOWED:
        return None
    if word == "elemlimit":
        return "The heater limit can't be changed from this app."
    if word in ("update", "undoupdate"):
        return "Use the Update card below. Stop the log first."
    if word == "allow":
        return "This app doesn't let other programs send commands to the dryer."
    return "This app doesn't know that command. Type /help."


class Keys:
    def __iter__(self):
        for line in sys.__stdin__:
            if line.strip("\r\n") == "\x03":
                break
            no = refused(line)
            if no:
                print(no, flush=True)
            else:
                yield line
        _thread.interrupt_main()


if __name__ == "__main__":
    tool = sys.argv[1]
    sys.argv = sys.argv[1:]
    sys.path.insert(0, os.path.dirname(tool))
    sys.stdin = Keys()
    runpy.run_path(tool, run_name="__main__")
