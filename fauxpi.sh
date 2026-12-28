#!/usr/bin/env bash
# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
# Faux Pi - Linux and macOS version of the Windows menu (Faux Pi.bat).
#   bash fauxpi.sh            menu (with Guided: steps 1-4 in order)
#   bash fauxpi.sh setup | test | backup | flash | restore | report | calibrate
#   bash fauxpi.sh log | update | undo | map | graphs | ports      over the J26 cable (J26 USB logger)
# Same tools, same safety checks and same logs as the .bat files.

set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT" || exit 1

if [ -t 1 ]; then G=$'\e[92m'; Y=$'\e[93m'; R=$'\e[91m'; N=$'\e[0m'; else G=; Y=; R=; N=; fi
say()  { printf '%s\n' "$*"; }
ok()   { printf '%s\n' "${G}$*${N}"; }
warn() { printf '%s\n' "${Y}$*${N}"; }
bad()  { printf '%s\n' "${R}$*${N}"; }
line() { say " ====================================================================="; }
pause() {   # automated tests (GitHub CI) set FAUXPI_UNATTENDED=1
  [ -n "${FAUXPI_UNATTENDED:-}" ] && return 0
  read -r -p "  Press Enter to continue (Ctrl+C to stop)... " _ || true
}
die()  { say; bad "$*"; exit 1; }

case "$ROOT" in *" "*) die " [X] The kit folder's path contains a space: $ROOT
     Move the folder somewhere without spaces, e.g. ~/FauxPi-Beta, and run it again." ;; esac

VENV="$ROOT/.venv-linux"
VPY="$VENV/bin/python"
FLASHER="$ROOT/tools/fauxpi.py"
BACKUPS="$ROOT/backups"
USER_TMPDIR="${TMPDIR:-}"
export TMPDIR="$ROOT/tmp"
mkdir -p "$TMPDIR" "$BACKUPS"
KITVER="$(tr -d '\r' < "$ROOT/tools/common.bat" | sed -n 's/^set "KITVER=\(.*\)"$/\1/p')"   # BSD sed (macOS) has no \r
[ -n "$KITVER" ] || KITVER="unknown"
if [ "$(uname -s)" = "Darwin" ]; then SYSNAME="macOS"; else SYSNAME="$(uname -s)"; fi
LAPTOP="$ROOT/J26 USB logger/laptop"
# Save each connection's speed and time to flash_log.txt and a full copy of the Python
# tools' output to session_log.txt, both in the board's backup folder (tools/kitlog.py).
export KITVER FAUXPI_KITLOG=1
stamp() { date '+%a %m/%d/%Y %H:%M:%S'; }

need_setup() {
  [ -x "$VPY" ] || die " [X] Run setup first:  bash fauxpi.sh setup"
}

# ---------------------------------------------------------------- probe + board
probe_check() {
  say " Looking for the ST-Link..."
  local out; out="$("$VPY" -I "$ROOT/tools/pyocd_run.py" list 2>&1)"; say "$out"
  if printf '%s' "$out" | grep -qi "No available debug probes"; then
    probe_help; return 1
  fi
  ok " [OK] ST-Link found."; say
}

probe_help() {
  say
  bad " [X] The computer can't see the ST-Link."
  say "     While you check it: VCC goes to the ST-Link's 3.3V pin."
  bad "     !!! NOTHING on 5V - 5 V DESTROYS the dryer's chip."
  say "     1. Plug it firmly into a USB port (try another port)."
  say "     2. If it still isn't found, your user may not have permission to use it."
  say "        Run  bash fauxpi.sh setup  again and allow the USB rule, then"
  say "        unplug and replug the ST-Link."
  say "     (Check:  lsusb | grep -i 0483  should list the ST-Link.)"
}

identify() {   # $1 = "new" for step 3; $2 = "haveid" if step 3 already read the ID
  if [ "${2:-}" != "haveid" ]; then
    say " Reading this board's ID..."
    rm -f "$TMPDIR/board_id.bin"
    local rc=0
    "$VPY" -I "$FLASHER" uid "$TMPDIR/board_id.bin" >"$TMPDIR/uid_log.txt" 2>&1 || rc=$?
    if [ $rc -eq 4 ]; then probe_help; return 1; fi
    [ $rc -eq 0 ] || rm -f "$TMPDIR/board_id.bin"
  fi
  local flag=""; [ "${1:-}" = "new" ] && flag="--new"
  "$VPY" -I "$ROOT/tools/board.py" select "$TMPDIR/board_id.bin" "$BACKUPS" "$TMPDIR/board.sh" $flag || return 1
  # shellcheck disable=SC1091
  . "$TMPDIR/board.sh"; export FLASHLOG
  say
}

checklist() {
  # The 5V warning (tools/warn5v.py), before every step that connects: a red screen,
  # then it waits until the person types 3.3. Q stops the step with nothing touched.
  "$VPY" -I "$ROOT/tools/warn5v.py" "$@"   # step 2 passes --measure (3.3V pin check)
}

# ---------------------------------------------------------------- 1 setup
find_python() {
  local c
  # FAUXPI_PYTHON: use this Python instead (the automatic tests set it)
  for c in ${FAUXPI_PYTHON:+"$FAUXPI_PYTHON"} python3.12 python3.13 python3.11 python3.10 python3.9 python3.8 python3; do
    if command -v "$c" >/dev/null 2>&1 &&
       "$c" -c 'import sys; sys.exit(0 if (3,8) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; then
      command -v "$c"; return 0
    fi
  done
  return 1
}

udev_rule() {
  if [ "$(uname -s)" != "Linux" ]; then ok "       Not needed on $SYSNAME: the ST-Link and the usual USB-TTL adapters work without it."; return 0; fi
  local rule=/etc/udev/rules.d/49-dryerflash-stlink.rules ttl=/etc/udev/rules.d/49-fauxpi-usb-ttl.rules yn
  if [ -f "$rule" ] && [ -f "$ttl" ]; then ok "       USB permission rules already installed."; return 0; fi
  say "       Linux needs one-time rules so your user can use the ST-Link and the USB-TTL"
  say "       adapter of the J26 cable without sudo. It will write (asks for your password):"
  [ -f "$rule" ] || say "         $rule"
  [ -f "$ttl" ] || say "         $ttl"
  read -r -p "       Install it now? Type Y and press Enter: " yn || yn=""
  if [ "$yn" != "Y" ] && [ "$yn" != "y" ]; then warn "       Skipped. If the ST-Link or the adapter can't be used later, run setup again."; return 0; fi
  # ST-Link V2, V2-1 and V3 (vendor 0483)
  [ -f "$rule" ] || sudo tee "$rule" >/dev/null <<'RULES' || { warn "       Couldn't write the rule."; return 0; }
# Faux Pi: let logged-in users use ST-Link programmers
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3748", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374b", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374e", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374f", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3752", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3753", MODE="0666", TAG+="uaccess"
RULES
  # USB-TTL adapters: FTDI, Silicon Labs CP210x, WCH CH340, Prolific PL2303 (serial ports only)
  [ -f "$ttl" ] || sudo tee "$ttl" >/dev/null <<'RULES' || { warn "       Couldn't write the rule."; return 0; }
# Faux Pi: let the logged-in user use USB-TTL adapters (the J26 cable)
SUBSYSTEM=="tty", SUBSYSTEMS=="usb", ATTRS{idVendor}=="0403", TAG+="uaccess"
SUBSYSTEM=="tty", SUBSYSTEMS=="usb", ATTRS{idVendor}=="10c4", TAG+="uaccess"
SUBSYSTEM=="tty", SUBSYSTEMS=="usb", ATTRS{idVendor}=="1a86", TAG+="uaccess"
SUBSYSTEM=="tty", SUBSYSTEMS=="usb", ATTRS{idVendor}=="067b", TAG+="uaccess"
RULES
  sudo udevadm control --reload-rules && sudo udevadm trigger
  ok "       Installed. Unplug and replug the ST-Link (or the adapter) before you use it."
}

cmd_setup() {
  line; say "  STEP 1 - SETUP  (run once, needs internet, a few minutes)"
  say "  No hardware needed."; line; say
  say " [1/5] Looking for Python 3.8-3.13..."
  local PY; PY="$(find_python)" || die " [X] No suitable Python found. Install Python 3.12 (or 3.8-3.13) with
     your package manager, e.g.  sudo apt install python3 python3-venv  then run setup again."
  say "       Using: $PY ($("$PY" --version 2>&1))"
  say " [2/5] Creating a private Python environment in this folder..."
  if [ -x "$VPY" ] && ! "$VPY" -c 'import sys; sys.exit(0 if (3,8) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; then
    warn "       Old environment uses an unsupported Python - rebuilding it..."; rm -rf "$VENV"
  fi
  # A setup that stopped partway (e.g. venv package missing) can leave an
  # environment without pip: rebuild it instead of trusting it.
  if [ -x "$VPY" ] && ! "$VPY" -m pip --version >/dev/null 2>&1; then
    warn "       The environment from an earlier try is incomplete - rebuilding it..."; rm -rf "$VENV"
  fi
  local PYV; PYV="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
  if [ ! -x "$VPY" ]; then
    if ! "$PY" -m venv "$VENV" || ! "$VPY" -m pip --version >/dev/null 2>&1; then
      rm -rf "$VENV"
      die " [X] Couldn't create the Python environment (no venv/pip for Python $PYV).
     On Debian/Ubuntu/Mint:  sudo apt install python$PYV-venv
     (Fedora: sudo dnf install python3-pip; macOS: install Python from python.org)
     Then run setup again."
    fi
  fi
  "$VPY" -m pip install --upgrade pip --quiet --disable-pip-version-check
  say "       Installing pyOCD (the flashing tool)..."
  "$VPY" -m pip install -r "$ROOT/requirements.txt" --quiet --disable-pip-version-check || die " [X] pyOCD didn't install."
  say " [3/5] Downloading support for the dryer's chip (GD32F303). Can take 1-3 minutes..."
  if ! "$VPY" -m pyocd list --targets 2>/dev/null | grep -qi gd32f303cb; then
    "$VPY" -m pyocd pack install gd32f303cb
    # pyOCD keeps a list without this chip when a site doesn't answer, and exits with 0.
    # chip_pack.py gets only this chip's pack. If that fails too: pyOCD's whole list again.
    for WAIT in 0 10 30; do
      "$VPY" -m pyocd list --targets 2>/dev/null | grep -qi gd32f303cb && break
      warn "       The chip list is incomplete (a download failed). Trying another way..."
      sleep "$WAIT"
      "$VPY" -I "$ROOT/tools/chip_pack.py" || "$VPY" -m pyocd pack install --update gd32f303cb
    done
    "$VPY" -m pyocd list --targets 2>/dev/null | grep -qi gd32f303cb || die " [X] Couldn't download support for the dryer's chip. The websites it comes from
     (keil.com, gd32mcu.com) aren't answering, or this computer is offline.
     Nothing is wrong with the kit. Check the internet, wait a while, run setup again."
  fi
  ok "       Chip support installed."
  say " [4/5] USB permission for the ST-Link and the J26 adapter..."
  udev_rule
  say " [5/5] Self-test (checks the kit's tools without touching any hardware)..."
  "$VPY" -I "$FLASHER" selftest || die " [X] Self-test failed."
  say; line; ok "  [OK] SETUP COMPLETE."; say "  Next: plug in the ST-Link and run:  bash fauxpi.sh test"; line
}

# ---------------------------------------------------------------- 2 test
cmd_test() {
  need_setup
  line; say "  STEP 2 - TEST THE CONNECTION   (only looks, changes nothing)"; line; say
  say "  Plug the ST-Link into your computer. Don't wire it to the dryer yet:"
  say "  first you'll measure its 3.3V pin."
  checklist --measure || exit 1
  probe_check || exit 1
  # One connection: chip status + its ID, stepping down from the fastest clock.
  local rc=0
  "$VPY" -I "$FLASHER" check "$TMPDIR/board_id.bin" || rc=$?
  if [ $rc -eq 4 ]; then probe_help; exit 1; fi
  if [ $rc -ne 0 ]; then
    say; line
    bad "  [X] The ST-Link works, but it can't reach the dryer's chip."
    say "  Usually a wire problem: press/wiggle the pins, check SWDIO and SWCLK"
    say "  aren't swapped, that 3.3V goes to the SQUARE hole (VCC), and GND is connected."
    bad "  !!! NOTHING on the ST-Link's 5V pin: 5 V DESTROYS the dryer's chip."
    say "  On most ST-Links 3.3V and 5V sit side by side - check the label."
    say "  With a multimeter: about 3.3 V between VCC and GND on the board while the"
    say "  ST-Link is plugged in (0 V = the board has no power). Also try a USB port"
    say "  on the computer itself (not a hub) or other jumper wires."
    line; exit 1
  fi
  "$VPY" -I "$ROOT/tools/board.py" show "$TMPDIR/board_id.bin" "$BACKUPS"
  say; line; ok "  [OK] CONNECTED. The computer can talk to the dryer's chip."
  say "  Next:  bash fauxpi.sh backup"; line
}

# ---------------------------------------------------------------- 3 backup
cmd_backup() {
  need_setup
  line; say "  STEP 3 - BACK UP THE DRYER'S CURRENT FIRMWARE   (read only, safe)"
  say "  Then checks it matches the factory version this kit was made for."; line; say
  checklist || exit 1
  # One connection reads the chip's ID and the whole firmware.
  local RAW="$TMPDIR/fauxpi_backup.bin" rc=0
  rm -f "$RAW"
  "$VPY" -I "$FLASHER" read "$RAW" --uid "$TMPDIR/board_id.bin" || rc=$?
  if [ $rc -eq 4 ]; then probe_help; exit 1; fi
  if [ $rc -ne 0 ] || [ ! -f "$RAW" ]; then
    say; line; bad "  [X] Couldn't read the firmware. Nothing was changed on the dryer."
    say "  Re-seat the wires, run the test step, then try again."; line; exit 1
  fi
  identify new haveid || exit 1
  local OUT; OUT="$BACKUPS/backup_$(date +%Y%m%d-%H%M%S).bin"
  mv -f "$RAW" "$OUT"
  say " Saved backups/$BOARD/$(basename "$OUT")"
  say; say " Checking the backup..."
  "$VPY" -I "$ROOT/tools/check_backup.py" "$OUT" "$BACKUPS"; local rc=$?
  local ST=""; [ -f "$STATUSFILE" ] && ST="$(head -n1 "$STATUSFILE" | tr -d '\r')"
  printf '%s | kit %s | step 3 backup and check | status %s\n' "$(stamp)" "$KITVER" "$ST" >> "$FLASHLOG"
  [ $rc -eq 0 ] || exit 1
  say; line; ok "  [OK] BACKUP DONE AND CHECKED."
  say "  Board $BOARD $BOARDLABEL"
  say "  Its copy is in backups/$BOARD/MY_FACTORY_BACKUP.bin"
  say "  Next:  bash fauxpi.sh flash"; line
}

# ---------------------------------------------------------------- 4 flash
ask_max() {
  say; "$VPY" -I "$ROOT/tools/setmax.py" --menu
  local MX YN PICK
  while :; do
    read -r -p "  Type the number [press Enter for 1]: " MX || MX=""
    PICK="$("$VPY" -I "$ROOT/tools/setmax.py" --pick "$MX" --sh)" || continue
    eval "$PICK"
    [ "$MAXC" = 90 ] && return 0
    [ "$TESTED" = 1 ] && break
    say; warn "  NOT YET TESTED: $LEVEL ($MAXC C) hasn't been run on a real dryer yet. See KNOWN ISSUES.pdf."
    say "    - Put a thermocouple in each chamber and watch the first runs."
    say "    - Stay nearby. Stop if you see an E code, smell hot plastic, or see"
    say "      any warping."
    say "    - The restore step puts the factory firmware back at any time."
    read -r -p "  Type Y to use $LEVEL ($MAXC C), or just press Enter to choose again: " YN || YN=""
    case "$YN" in y|Y) break ;; *) continue ;; esac
  done
  MAXFILE="$BACKUPS/MY_MOD_${MAXC}C.bin"
  cp -f "$FWFILE" "$MAXFILE" || return 1
  "$VPY" -I "$ROOT/tools/setmax.py" "$MAXFILE" "$MAXC" || return 1
  FWFILE="$MAXFILE"
}

calibrate_next() {   # shown right after a successful step 4
  say; say "  NEXT: CALIBRATE YOUR OWN DRYER"
  say "  The temperatures now come from starting values measured on the"
  say "  developer's dryer. Yours can be a few degrees off. With a K-type"
  say "  thermocouple at the spool, pick how you want to correct them:"; say
  say "    1 = On the dryer itself (no re-flash). At 4-5 settings per chamber,"
  say "        match the display to the probe with the dryer's buttons."
  say "        How: \"ON-SCREEN CALIBRATION.pdf\"."
  say "    2 = Readings on the computer. Write down the probe reading at 40, 55,"
  say "        70, 85 and 100 C in each chamber (a two-probe meter does both"
  say "        chambers at once), enter them with  bash fauxpi.sh calibrate,"
  say "        then flash again. That clears any on-screen points, because they"
  say "        were corrections to the old starting values."
  say "        How: \"CALIBRATION - DMM and K-type method.pdf\"."
  say "    3 = Later. The dryer works now; just know the display may be off by a"
  say "        few degrees until you calibrate."; say
  local CP=""; read -r -p "  Type 1, 2 or 3 [press Enter for 3]: " CP || CP=""
  case "$CP" in
    1) say; say "  On the dryer: probe at the spool, set the chamber, wait until steady,"
       say "  hold UP+DOWN about 2 s until CAL blinks, press SET twice, then UP/DOWN"
       say "  until the display matches the probe. SET saves. Details: ON-SCREEN CALIBRATION.pdf"
       printf '%s | kit %s | calibration next: on the dryer\n' "$(stamp)" "$KITVER" >> "$FLASHLOG" ;;
    2) say; say "  Measure 40, 55, 70, 85 and 100 C in each chamber, then run"
       say "  bash fauxpi.sh calibrate  and  bash fauxpi.sh flash  again."
       printf '%s | kit %s | calibration next: readings + calibrate step\n' "$(stamp)" "$KITVER" >> "$FLASHLOG" ;;
    *) say; say "  OK - calibrate later, with either method."
       printf '%s | kit %s | calibration next: later\n' "$(stamp)" "$KITVER" >> "$FLASHLOG" ;;
  esac
}

VIA=""
cmd_flash() {   # with VIA=J26 (cmd_update): the same build, but it goes in over the J26 cable
  need_setup
  line; say "  STEP 4 - FLASH THE MOD"; line; say
  if [ "$VIA" = J26 ]; then
    say "  Over the J26 cable: the dryer stays closed and plugged in, no ST-Link."
    say "  Both chambers must be off. It works only if the dryer already has the"
    say "  J26 updater, which this step puts on over the ST-Link the first time."; say
    last_board || exit 1
  else
    checklist || exit 1
    identify || exit 1
  fi
  local STATUS=""; [ -f "$STATUSFILE" ] && STATUS="$(head -n1 "$STATUSFILE" | tr -d '\r')"
  [ -f "$MYMOD" ] || STATUS=""
  case "$STATUS" in
    STOCK_MATCH|SETTINGS_ONLY|ALREADY_MOD) say "  Backup check for this board: $STATUS  (good)"; say ;;
    *) die " [STOP] No good backup of this board yet, or step 3 said STOP.
        Run  bash fauxpi.sh backup  first and make sure it ends with
        [OK] BACKUP DONE AND CHECKED." ;;
  esac
  "$VPY" -I "$ROOT/tools/update_mymod.py" "$MYMOD" || exit 1

  # Every flash gets the on-screen calibration build: with no on-screen points saved
  # it reads exactly like the plain per-chamber build; how to calibrate is chosen
  # after the flash. Fallback for an on-screen problem only (not in the menu):
  #   FAUXPI_PLAIN_PERCHAMBER=1 bash fauxpi.sh flash
  local FWFILE; CALNOTE=""
  if [ -n "${FAUXPI_PLAIN_PERCHAMBER:-}" ]; then
    "$VPY" -I "$ROOT/tools/make_percal.py" "$MYMOD" "$MYMODPC" || exit 1
    "$VPY" -I "$ROOT/tools/aotimer.py" "$MYMODPC" || exit 1
    "$VPY" -I "$ROOT/tools/steadyheat.py" "$MYMODPC" || exit 1
    "$VPY" -I "$ROOT/tools/safetystops.py" "$MYMODPC" || exit 1
    FWFILE="$MYMODPC"; CALNOTE="per-chamber, see tools/per_chamber_calibration.txt"
    say; say "  Using the PLAIN per-chamber build (FAUXPI_PLAIN_PERCHAMBER is set):"
    say "  no on-screen calibration on the dryer."
  else
    "$VPY" -I "$ROOT/tools/make_oscal.py" "$MYMOD" "$MYMODOS" "$BACKUPS/ONSCREEN_POINTS.bin" || exit 1
    "$VPY" -I "$ROOT/tools/uartstat.py" "$MYMODOS" || exit 1
    "$VPY" -I "$ROOT/tools/j26cmd.py" "$MYMODOS" || exit 1
    "$VPY" -I "$ROOT/tools/steadyheat.py" "$MYMODOS" || exit 1
    "$VPY" -I "$ROOT/tools/safetystops.py" "$MYMODOS" || exit 1
    FWFILE="$MYMODOS"; CALNOTE="on-screen calibration"
    say; say "  Calibration: per-chamber starting values (above), with on-screen"
    say "  calibration built in for fine-tuning on the dryer after this step."
  fi
  ask_max || exit 1
  say; say "  Heat level: $LEVEL ($MAXC C)"
  # Always the last change to the image: it saves a checksum of the finished program.
  [ -n "${FAUXPI_PLAIN_PERCHAMBER:-}" ] || "$VPY" -I "$ROOT/tools/j26updater.py" "$FWFILE" "$KITVER $MAXC C" || exit 1
  if [ "$VIA" = J26 ]; then j26_write; return; fi
  say; say "  The flasher will show a safety warning. Type 1 and press Enter to flash."; say
  if "$VPY" -I "$FLASHER" write "$FWFILE"; then
    printf '%s | kit %s | step 4 flash mod | %s %s C | calibration %s | board %s | backup check %s | RESULT OK, verified\n' \
      "$(stamp)" "$KITVER" "$LEVEL" "$MAXC" "$CALNOTE" "$BOARD" "$STATUS" >> "$FLASHLOG"
    say; line; ok "  [OK] SUCCESS - $LEVEL ($MAXC C) IS ON THE DRYER AND VERIFIED."
    say "  Unplug the ST-Link, remove the 4 wires and put the dryer back together."; line
    [ -n "${FAUXPI_PLAIN_PERCHAMBER:-}" ] || calibrate_next
  else
    printf '%s | kit %s | step 4 flash mod | %s %s C | calibration %s | RESULT FAILED\n' \
      "$(stamp)" "$KITVER" "$LEVEL" "$MAXC" "$CALNOTE" >> "$FLASHLOG"
    say; line; bad "  [X] FLASH DID NOT COMPLETE OR DIDN'T VERIFY."
    say "  DON'T PANIC - the dryer can't be bricked this way; SWD always works."
    say "  Re-seat the wires and run this step again. If it keeps failing, run the"
    say "  restore step and send the output to whoever gave you this kit."; line; exit 1
  fi
}

# ---------------------------------------------------------------- 5 restore
cmd_restore() {
  need_setup
  line; say "  RESTORE FACTORY FIRMWARE  (undo the mod, back to 75 C max)"; line; say
  checklist || exit 1
  identify || exit 1
  [ -f "$MYBACKUP" ] || die " [X] There's no factory backup for this board yet.
     Run  bash fauxpi.sh backup  first. It saves a factory copy even if the
     dryer already has a mod on it (the mod is undone and checked against factory)."
  say "  This puts back THIS BOARD'S OWN factory backup:"
  say "    backups/$BOARD/MY_FACTORY_BACKUP.bin"; say
  read -r -p "  Type 1 to restore it, anything else cancels: " CH || CH=""
  [ "$CH" = "1" ] || { say "  Canceled. Nothing was changed."; exit 1; }
  say; say "  The flasher will show a safety warning. Type 1 and press Enter."; say
  if "$VPY" -I "$FLASHER" write "$MYBACKUP"; then
    printf '%s | kit %s | step 5 restore factory | choice 1 | RESULT OK, verified\n' "$(stamp)" "$KITVER" >> "$FLASHLOG"
    say; line; ok "  [OK] FACTORY FIRMWARE RESTORED AND VERIFIED."; line
  else
    printf '%s | kit %s | step 5 restore factory | choice 1 | RESULT FAILED\n' "$(stamp)" "$KITVER" >> "$FLASHLOG"
    die " [X] Didn't complete. Re-seat the wires and run this again."
  fi
}

# ---------------------------------------------------------------- 6 report
cmd_report() {
  line; say "  STEP 6 - MAKE A TEST REPORT   (no hardware needed)"; line; say
  local RPT="$ROOT/TEST REPORT.txt" made=0
  if [ -x "$VPY" ]; then
    if "$VPY" -I "$ROOT/tools/board.py" last "$BACKUPS" "$TMPDIR/board.sh"; then
      . "$TMPDIR/board.sh"; export FLASHLOG
      "$VPY" -I "$ROOT/tools/make_report.py" "$ROOT" "$KITVER" "$BACKUPS" "$BOARD" && made=1
    else
      say "  No dryer has been backed up in this folder yet, so the report covers the"
      say "  kit and this computer only. That's fine if a step stopped early."
      "$VPY" -I "$ROOT/tools/make_report.py" "$ROOT" "$KITVER" && made=1
    fi
  fi
  if [ "$made" = 0 ]; then
    say "  Making a short report (setup hasn't been run here, or Python couldn't"
    say "  start). Run  bash fauxpi.sh setup  first for a full report."
    { echo "FAUX PI - TEST REPORT [SHORT]"
      echo "=========================================="
      echo "Faux Pi by OzarkVigilanceCommittee"
      echo "Generated : $(stamp)"
      echo "Kit       : $KITVER"
      echo "Setup     : NOT RUN or Python not working in this kit folder"
      echo "System    : $(uname -sr)"
      echo
      echo "Which step stopped, and the last lines it showed: ________________"
      echo
      echo "What you were doing, and anything else you noticed: ______________"
      echo
      echo "Please attach a screenshot of the terminal."
    } > "$RPT"
  fi
  ok " [OK] Created \"TEST REPORT.txt\" in the kit folder. Fill in the blanks and send it back."
  if [ -z "${FAUXPI_UNATTENDED:-}" ] && command -v xdg-open >/dev/null 2>&1; then xdg-open "$ROOT/TEST REPORT.txt" >/dev/null 2>&1 & fi
}

# ---------------------------------------------------------------- J26 cable ---------
last_board() {   # over the cable there is no ST-Link to read the ID: the last board used here
  "$VPY" -I "$ROOT/tools/board.py" last "$BACKUPS" "$TMPDIR/board.sh" || return 1
  # shellcheck disable=SC1091
  . "$TMPDIR/board.sh"; export FLASHLOG
}

j26_log() { printf '%s | kit %s | %s | %s\n' "$(stamp)" "$KITVER" "$1" "$2" >> "$FLASHLOG"; }

j26_done() {   # $1 = what, $2 = j26flash.py's exit code: 0 done, 4 already on the dryer, anything else not done
  case "$2" in
    0) j26_log "$1 | board $BOARD" "RESULT OK, verified" ;;
    4) j26_log "$1 | board $BOARD" "nothing to do, already on the dryer" ;;
    *) j26_log "$1" "NOT DONE"; return 1 ;;
  esac
}

j26_write() {
  local rc=0; say
  "$VPY" -I "$ROOT/tools/j26flash.py" write "$FWFILE" --board "$BOARD" --backups "$BACKUPS" || rc=$?
  j26_done "J26 update | $LEVEL $MAXC C" $rc
}

cmd_update() { VIA=J26; cmd_flash; }

cmd_undo() {
  need_setup
  line; say "  UNDO THE LAST J26 UPDATE"; line; say
  last_board || exit 1
  local rc=0
  "$VPY" -I "$ROOT/tools/j26flash.py" undo --board "$BOARD" --backups "$BACKUPS" || rc=$?
  j26_done "J26 undo" $rc
}

j26_tool() {   # runs a tool from "J26 USB logger/laptop"; these work before setup too, with any Python from 3.8
  local py="$VPY" tool="$1"; shift
  [ -x "$py" ] || py="$(find_python)" || py="$(command -v python3)" || die " [X] No Python found. Install Python 3.12 (or 3.8-3.13), then try again."
  "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null || die " [X] This needs Python 3.8 or newer."
  ( if [ -n "$USER_TMPDIR" ]; then TMPDIR="$USER_TMPDIR"; else unset TMPDIR; fi
    exec "$py" -I "$LAPTOP/$tool" "$@" )
}

cmd_log() {
  local rc
  while :; do      # code 75 = an update over the cable brought new logger files: start it again
    rc=0; j26_tool fauxpi_bridge.py usb-log "$@" || rc=$?
    [ $rc -eq 75 ] || return $rc
  done
}

cmd_ports() { j26_tool fauxpi_bridge.py ports; }

cmd_graphs() {
  local d="$*"
  [ -n "$d" ] || read -r -p "Which day? YYYY-MM-DD (two dates with a space = a range; just Enter = today): " d || d=""
  # shellcheck disable=SC2086
  j26_tool fauxpi_bridge.py graphs $d
}

cmd_map() {
  local w="$*"
  say "Both chambers EMPTY, lids closed, the J26 log open in another terminal window. Stay at home during the runs."; say
  [ -n "$w" ] || read -r -p "Which chamber? left, right or both (add cold, warm or steps for one run; result = only the table): " w || w=""
  [ -n "$w" ] || return 0
  # shellcheck disable=SC2086
  j26_tool j26map.py $w
}

# ---------------------------------------------------------------- 7 calibrate
cmd_calibrate() {
  need_setup
  line; say "  STEP 7 - PER-CHAMBER CALIBRATION HELPER  (optional, no hardware)"; line
  say "  How to measure: \"CALIBRATION - DMM and K-type method.pdf\""
  say "  Measure each chamber at 40, 55, 70, 85 and 100 C (95 for Crispy, 90 for"
  say "  Original Recipe), with no on-screen points saved on the dryer."
  say "  Your editor opens tools/calibration_points.csv. Replace the example"
  say "  readings with yours, save, and close the editor to continue."; say
  pause
  "${EDITOR:-nano}" "$ROOT/tools/calibration_points.csv"
  say; say " Calculating..."
  if "$VPY" -I "$ROOT/tools/fit_calibration.py" "$ROOT/tools/calibration_points.csv"; then
    say; ok "  [OK] Saved. Run  bash fauxpi.sh flash  to put these values on the dryer."
    say "  They become its starting values; flashing clears any on-screen points,"
    say "  because those were corrections to the old values."
  else
    die " [X] Nothing was changed. Fix the readings in the file and try again."
  fi
}

status() {
  if [ -x "$VPY" ]; then say "  Setup:  done"; else say "  Setup:  not done yet - start with 1 or g"; fi
  local lb="" bd lbl bst last
  [ -f "$BACKUPS/LAST_BOARD.txt" ] && lb="$(head -n1 "$BACKUPS/LAST_BOARD.txt" | tr -d '\r')"
  if [ -z "$lb" ]; then say "  Dryer:  none backed up on this computer yet"; return 0; fi
  bd="$BACKUPS/$lb"; lbl="$lb"; bst="none yet"
  [ -f "$bd/label.txt" ] && lbl="$(head -n1 "$bd/label.txt" | tr -d '\r')"
  [ -f "$bd/backup_status.txt" ] && bst="$(head -n1 "$bd/backup_status.txt" | tr -d '\r')"
  say "  Dryer:  $lbl   backup check: $bst"
  if [ -s "$bd/flash_log.txt" ]; then
    last="$(tail -n1 "$bd/flash_log.txt" | tr -d '\r')"
    say "  Last:   $(printf '%s' "$last" | awk -F'|' '{print $1"-"$3"-"$4}')"
    case "$last" in *FAILED*) bad "          (that step FAILED - see its message)" ;; esac
  fi
}

runstep() {  # $1 = step function; runs in a subshell; offers a retry if it fails
  local a
  while :; do
    ( "$1" ) && return 0
    say; warn "  That step didn't finish. Fix what it said (wires, power, folder...), then:"
    while :; do
      read -r -p "  Type R to try it again, or M to go back to the menu: " a || return 1
      case "$a" in r|R) break ;; m|M) return 1 ;; esac
    done
    say
  done
}

guided() {
  if [ ! -x "$VPY" ]; then runstep cmd_setup || return 1; fi
  runstep cmd_test && runstep cmd_backup && runstep cmd_flash
}

j26_menu() {
  local c
  while :; do
    say; line; say "  J26 CABLE   (USB-TTL adapter on the dryer's J26 header, no ST-Link)"; line
    say "    1  Log window: live log, phone page, notes, commands (type /help in it)"
    say "    2  Update the dryer over the cable      3  Undo the last update"
    say "    4  Heater limit map (needs the log window open in a second terminal)"
    say "    5  Graphs from a day's log              6  Show USB serial ports"
    say "    b  Back to the menu"
    read -r -p "  Choose: " c || return 0
    case "$c" in
      1) runstep cmd_log ;; 2) runstep cmd_update ;; 3) runstep cmd_undo ;; 4) runstep cmd_map ;;
      5) runstep cmd_graphs ;; 6) runstep cmd_ports ;; b|B) return 0 ;; *) continue ;;
    esac
    say; pause
  done
}

menu() {
  while :; do
    say; line; say "  FAUX PI $KITVER - $SYSNAME   by OzarkVigilanceCommittee"; line
    status; say
    say "    1  Setup (once)            5  Restore factory firmware"
    say "    2  Test connection         6  Make test report"
    say "    3  Back up + check         7  Per-chamber calibration helper"
    say "    4  Flash the mod                j  J26 cable: log, update, undo, heater map"
    say "    g  Guided: steps 1-4 in order, stopping at the first [X]"
    say "    q  Quit"
    read -r -p "  Choose: " c || exit 0
    case "$c" in
      1) runstep cmd_setup ;; 2) runstep cmd_test ;; 3) runstep cmd_backup ;; 4) runstep cmd_flash ;;
      5) runstep cmd_restore ;; 6) runstep cmd_report ;; 7) runstep cmd_calibrate ;;
      g|G) guided || { say; warn "  Guided stopped. Choose g again, or that step's number, to carry on."; } ;;
      j|J) j26_menu; continue ;;
      q|Q) exit 0 ;;
      *) continue ;;
    esac
    say; pause
  done
}

case "${1:-}" in
  setup) cmd_setup ;; test) cmd_test ;; backup) cmd_backup ;; flash) cmd_flash ;;
  restore) cmd_restore ;; report) cmd_report ;; calibrate) cmd_calibrate ;;
  log) shift; cmd_log "$@" ;; update) cmd_update ;; undo) cmd_undo ;; ports) cmd_ports ;;
  map) shift; cmd_map "$@" ;; graphs) shift; cmd_graphs "$@" ;;
  "") menu ;;
  *) say "Usage: bash fauxpi.sh [setup|test|backup|flash|restore|report|calibrate]"
     say "       bash fauxpi.sh [log|update|undo|map|graphs|ports]   over the J26 cable"; exit 2 ;;
esac; exit $?   # on one line with esac: a kit update may replace this file while the log runs
