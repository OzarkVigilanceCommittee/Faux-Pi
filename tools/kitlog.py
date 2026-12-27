# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Saves what the kit's Python tools do, in the connected board's backup folder:

  flash_log.txt    one extra line per SWD connection: what it did, how long, what speed
  session_log.txt  a full copy of everything the kit's Python tools print, with what
                   you typed at their prompts

Only on when the step scripts set FAUXPI_KITLOG=1. Before the board is known (step 2,
and the start of step 3) lines wait in the kit's tmp folder and are filed into the
board's logs by the next tool that knows the board. Color codes are stripped and your
home folder is written as %USERPROFILE%, so the log carries no user name.
"""
import builtins
import os
import re
import sys
import tempfile
import time

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_PEND_SESSION = "fauxpi_pending_session.txt"
_PEND_FLASHLOG = "fauxpi_pending_flashlog.txt"
_HOME = os.path.expanduser("~")
# Any user folder, in any spelling: C:\Users\Name, C:/Users/NAME~1 (pyOCD writes the
# short 8.3 name with forward slashes), /home/name, /Users/name.
_WIN_USERS = re.compile(r"(?i)\b[A-Z]:[\\/]+Users[\\/]+(?:[^\\/\r\n\"'<>|]+(?=[\\/])|[^\\/\s\"'<>|]+)")
_NIX_USERS = re.compile(r"(?<![\w.])/(?:home|Users)/[^/\s\"']+")
_USER = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
_state = {"on": False, "partial": ""}
_hidden = []                                   # words for the screen only, e.g. a dryer's label
private = False                                # True while an answer that stays out of the log is typed


def enabled():
    return os.environ.get("FAUXPI_KITLOG") == "1"


def stamp():
    """Same look as the step scripts' %DATE% %TIME%: Thu 12/03/2026 21:04:05.27"""
    t = time.time()
    return time.strftime("%a %m/%d/%Y %H:%M:%S", time.localtime(t)) + f".{int(t % 1 * 100):02d}"


def _board_files():
    fl = os.environ.get("FLASHLOG", "")
    if fl and os.path.isdir(os.path.dirname(fl)):
        return fl, os.path.join(os.path.dirname(fl), "session_log.txt")
    return None, None


def _pending(name):
    return os.path.join(tempfile.gettempdir(), name)


def hide(word):
    if len(word) > 2 and word not in _hidden:
        _hidden.append(word)


def _clean(text):
    """No color codes, and no user name: every user-folder path becomes %USERPROFILE%,
    and the account name itself becomes <user> wherever else it shows up."""
    text = _ANSI.sub("", text)
    if _HOME and len(_HOME) > 3:
        text = text.replace(_HOME, "%USERPROFILE%")
    text = _WIN_USERS.sub("%USERPROFILE%", text)
    text = _NIX_USERS.sub("%USERPROFILE%", text)
    if len(_USER) > 2:
        text = re.sub(r"(?i)(?<![\w])" + re.escape(_USER) + r"(?![\w])", "<user>", text)
    for word in _hidden:
        text = text.replace(word, "<label>")
    return text


def _append(path, text):
    try:
        with open(path, "a", encoding="utf-8", newline="") as f:
            f.write(text.replace("\r\n", "\n").replace("\n", os.linesep))
    except OSError:
        pass                                   # logging never stops a step


def _file_held(flashlog, session):
    """The board is known: file every held line (both kinds) into its logs."""
    for pend, target in ((_pending(_PEND_FLASHLOG), flashlog), (_pending(_PEND_SESSION), session)):
        if os.path.isfile(pend):
            try:
                with open(pend, encoding="utf-8") as f:
                    held = f.read()
                os.remove(pend)
                _append(target, held)
            except OSError:
                pass


def _write(kind, text):
    """kind 'session' or 'flashlog'. Held until the board is known, then filed."""
    flashlog, session = _board_files()
    if flashlog is None:
        _append(_pending(_PEND_SESSION if kind == "session" else _PEND_FLASHLOG), text)
        return
    _file_held(flashlog, session)
    _append(flashlog if kind == "flashlog" else session, text)


def _line(text):
    """One finished output line. A progress bar redraws with \\r: keep its last state."""
    text = _clean(text.split("\r")[-1] if "\r" in text.rstrip("\r") else text.rstrip("\r"))
    _write("session", text + "\n")


def _feed(text):
    data = _state["partial"] + text
    *lines, rest = data.split("\n")
    for ln in lines:
        _line(ln)
    _state["partial"] = rest


class _TeeBuffer:
    def __init__(self, raw):
        self._raw = raw

    def write(self, b):
        n = self._raw.write(b)
        _feed(bytes(b).decode("utf-8", "replace"))
        return n

    def __getattr__(self, name):
        return getattr(self._raw, name)


class _Tee:
    def __init__(self, stream):
        self._stream = stream
        self.buffer = _TeeBuffer(stream.buffer) if hasattr(stream, "buffer") else None

    def write(self, s):
        n = self._stream.write(s)
        _feed(s)
        return n

    def __getattr__(self, name):
        return getattr(self._stream, name)


def start():
    """Call once at the top of a tool. Copies its output to session_log.txt."""
    if _state["on"] or not enabled():
        return
    _state["on"] = True
    args = " ".join(os.path.basename(a) if (os.sep in a or "/" in a) else a for a in sys.argv[1:])
    kit = os.environ.get("KITVER", "")
    _write("session", f"\n===== {stamp()} | kit {kit} | {os.path.basename(sys.argv[0])} {args}\n")
    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)
    real_input = builtins.input

    def logged_input(prompt=""):
        answer = real_input(prompt)
        shown = "<label>" if private and answer.strip() else answer
        _feed(f"  [typed: {shown}]\n")         # the prompt itself is already on the line
        return answer
    builtins.input = logged_input


def flush():
    if _state["partial"]:
        _line(_state["partial"])
        _state["partial"] = ""


def log_only(text):
    """One line for session_log.txt only, not shown on screen (e.g. pyOCD's harmless
    "Invalid coresight component" warning). Nothing happens when logging is off."""
    if not _state["on"]:
        return
    flush()
    _line(text)


def note(text):
    """One plain flash_log.txt line, e.g. the step 2 reading of the ST-Link's 3.3V pin."""
    if not enabled():
        return
    _write("flashlog", f"{stamp()} | kit {os.environ.get('KITVER', '')} | {text}\n")


def connection(what, khz, seconds, result="ok"):
    """One flash_log.txt line per SWD connection attempt."""
    if not enabled():
        return
    kit = os.environ.get("KITVER", "")
    if result == "ok":
        tail = f"{seconds:.1f} s at {khz} kHz"
    elif result == "noprobe":
        tail = "no ST-Link found"
    else:
        tail = f"FAILED at {khz} kHz after {seconds:.1f} s"
    _write("flashlog", f"{stamp()} | kit {kit} | connection {what} | {tail}\n")


import atexit  # noqa: E402
atexit.register(flush)
