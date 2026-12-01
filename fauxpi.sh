#!/usr/bin/env bash
# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
# Faux Pi - Linux version of the Windows menu (Faux Pi.bat).
#   bash fauxpi.sh            menu (with Guided: steps 1-4 in order)
#   bash fauxpi.sh setup | test | backup | flash | restore | report | calibrate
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
export TMPDIR="$ROOT/tmp"
mkdir -p "$TMPDIR" "$BACKUPS"
KITVER="$(tr -d '\r' < "$ROOT/tools/common.bat" | sed -n 's/^set "KITVER=\(.*\)"$/\1/p')"   # BSD sed (macOS) has no \r
[ -n "$KITVER" ] || KITVER="unknown"
stamp() { date '+%a %m/%d/%Y %H:%M:%S'; }

need_setup() {
  [ -x "$VPY" ] || die " [X] Run setup first:  bash fauxpi.sh setup"
}

# ---------------------------------------------------------------- probe + board
probe_check() {
  say " Looking for the ST-Link..."
  local out; out="$("$VPY" -I "$ROOT/tools/pyocd_run.py" list 2>&1)"; say "$out"
  if printf '%s' "$out" | grep -qi "No available debug probes"; then
    say
    bad " [X] The computer can't see the ST-Link."
    say "     1. Plug it firmly into a USB port (try another port)."
    say "     2. If it still isn't found, your user may not have permission to use it."
    say "        Run  bash fauxpi.sh setup  again and allow the USB rule, then"
    say "        unplug and replug the ST-Link."
    say "     (Check:  lsusb | grep -i 0483  should list the ST-Link.)"
    return 1
  fi
  ok " [OK] ST-Link found."; say
}

identify() {   # $1 = "new" for step 3
  probe_check || return 1
  say " Reading this board's ID..."
  rm -f "$TMPDIR/board_id.bin"
  "$VPY" -I "$FLASHER" uid "$TMPDIR/board_id.bin" >"$TMPDIR/uid_log.txt" 2>&1 || rm -f "$TMPDIR/board_id.bin"
  local flag=""; [ "${1:-}" = "new" ] && flag="--new"
  "$VPY" -I "$ROOT/tools/board.py" select "$TMPDIR/board_id.bin" "$BACKUPS" "$TMPDIR/board.sh" $flag || return 1
  # shellcheck disable=SC1091
  . "$TMPDIR/board.sh"
  say
}

checklist() {
  say "  Before you press Enter:"
  say "    [ ] Dryer power cord UNPLUGGED from the wall"
  say "    [ ] ST-Link plugged in"
  say "    [ ] 4 wires:  3.3V-VCC (square hole)   SWDIO-DIO   SWCLK-CLK   GND-GND"
  say "    [ ] Nothing on RST, nothing on 5V"
  say
  pause
}

# ---------------------------------------------------------------- 1 setup
find_python() {
  local c
  for c in python3.12 python3.13 python3.11 python3.10 python3.9 python3.8 python3; do
    if command -v "$c" >/dev/null 2>&1 &&
       "$c" -c 'import sys; sys.exit(0 if (3,8) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; then
      command -v "$c"; return 0
    fi
  done
  return 1
}

udev_rule() {
  if [ "$(uname -s)" != "Linux" ]; then ok "       Not needed on $(uname -s): the ST-Link works without a driver."; return 0; fi
  local rule=/etc/udev/rules.d/49-dryerflash-stlink.rules
  if [ -f "$rule" ]; then ok "       USB permission rule already installed."; return 0; fi
  say "       Linux needs a one-time rule so your user can use the ST-Link without sudo."
  say "       It will write $rule (asks for your password)."
  read -r -p "       Install it now? Type Y and press Enter: " yn || yn=""
  if [ "$yn" != "Y" ] && [ "$yn" != "y" ]; then warn "       Skipped. If the ST-Link isn't found later, run setup again."; return 0; fi
  # ST-Link V2, V2-1 and V3 (vendor 0483)
  sudo tee "$rule" >/dev/null <<'RULES' || { warn "       Couldn't write the rule."; return 0; }
# Faux Pi: let logged-in users use ST-Link programmers
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3748", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374b", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374e", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374f", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3752", MODE="0666", TAG+="uaccess"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="3753", MODE="0666", TAG+="uaccess"
RULES
  sudo udevadm control --reload-rules && sudo udevadm trigger
  ok "       Installed. Unplug and replug the ST-Link before step 2."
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
  "$VPY" -m pip install "pyocd>=0.36" --quiet --disable-pip-version-check || die " [X] pyOCD didn't install."
  say " [3/5] Downloading support for the dryer's chip (GD32F303). Can take 1-3 minutes..."
  if ! "$VPY" -m pyocd list --targets 2>/dev/null | grep -qi gd32f303cb; then
    "$VPY" -m pyocd pack install gd32f303cb
    "$VPY" -m pyocd list --targets 2>/dev/null | grep -qi gd32f303cb || die " [X] Chip support didn't install."
  fi
  ok "       Chip support installed."
  say " [4/5] USB permission for the ST-Link..."
  udev_rule
  say " [5/5] Self-test (checks the kit's tools without touching any hardware)..."
  "$VPY" -I "$FLASHER" selftest || die " [X] Self-test failed."
  say; line; ok "  [OK] SETUP COMPLETE."; say "  Next: plug in the ST-Link and run:  bash fauxpi.sh test"; line
}

# ---------------------------------------------------------------- 2 test
cmd_test() {
  need_setup
  line; say "  STEP 2 - TEST THE CONNECTION   (only looks, changes nothing)"; line; say
  checklist
  probe_check || exit 1
  say " Talking to the dryer's chip..."
  if ! "$VPY" -I "$ROOT/tools/pyocd_run.py" cmd -W -t gd32f303cb -f 500k -c status; then
    say; say " First try failed. Trying again at a slower speed..."
    if ! "$VPY" -I "$ROOT/tools/pyocd_run.py" cmd -W -t gd32f303cb -f 200k -c status; then
      say; line
      bad "  [X] The ST-Link works, but it can't reach the dryer's chip."
      say "  Usually a wire problem: press/wiggle the pins, check SWDIO and SWCLK"
      say "  aren't swapped, that 3.3V goes to the SQUARE hole (VCC), and GND is connected."
      say "  With a multimeter: about 3.3 V between VCC and GND on the board while the"
      say "  ST-Link is plugged in (0 V = the board has no power). Also try a USB port"
      say "  on the computer itself (not a hub) or other jumper wires."
      line; exit 1
    fi
  fi
  rm -f "$TMPDIR/board_id.bin"
  "$VPY" -I "$FLASHER" uid "$TMPDIR/board_id.bin" >/dev/null 2>&1
  "$VPY" -I "$ROOT/tools/board.py" show "$TMPDIR/board_id.bin" "$BACKUPS"
  say; line; ok "  [OK] CONNECTED. The computer can talk to the dryer's chip."
  say "  Next:  bash fauxpi.sh backup"; line
}

# ---------------------------------------------------------------- 3 backup
cmd_backup() {
  need_setup
  line; say "  STEP 3 - BACK UP THE DRYER'S CURRENT FIRMWARE   (read only, safe)"
  say "  Then checks it matches the factory version this kit was made for."; line; say
  checklist
  identify new || exit 1
  local OUT; OUT="$BACKUPS/backup_$(date +%Y%m%d-%H%M%S).bin"
  if ! "$VPY" -I "$FLASHER" read "$OUT" || [ ! -f "$OUT" ]; then
    say; line; bad "  [X] Couldn't read the firmware. Nothing was changed on the dryer."
    say "  Re-seat the wires, run the test step, then try again."; line; exit 1
  fi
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
    say; warn "  NOT YET TESTED: $LEVEL ($MAXC C) hasn't been run on a real dryer yet. See KNOWN ISSUES.txt."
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

cmd_flash() {
  need_setup
  line; say "  STEP 4 - FLASH THE MOD"; line; say
  checklist
  identify || exit 1
  local STATUS=""; [ -f "$STATUSFILE" ] && STATUS="$(head -n1 "$STATUSFILE" | tr -d '\r')"
  [ -f "$MYMOD" ] || STATUS=""
  case "$STATUS" in
    STOCK_MATCH|SETTINGS_ONLY|ALREADY_MOD) say "  Backup check for this board: $STATUS  (good)"; say ;;
    *) die " [STOP] No good backup of this board yet, or step 3 said STOP.
        Run  bash fauxpi.sh backup  first and make sure it ends with
        [OK] BACKUP DONE AND CHECKED." ;;
  esac
  "$VPY" -I "$ROOT/tools/update_mymod.py" "$MYMOD" || exit 1

  say " ---------------------------------------------------------------------"
  say "  CALIBRATION TYPE"
  say "    1 = Per-chamber: each chamber gets its own temperature correction."
  say "        Uses tools/per_chamber_calibration.txt.  [Enter]"
  say "        Includes the Always On drying timer (beta)."
  say "    2 = ON-SCREEN calibration (beta): start values as in 1,"
  say "        then fine-tune on the dryer. See \"ON-SCREEN CALIBRATION.txt\"."
  say "        Includes the Always On drying timer too (\"ALWAYS ON TIMER.txt\")."
  say " ---------------------------------------------------------------------"
  local CT FWFILE; CALNOTE=""
  while :; do
    read -r -p "  Type 1 or 2 [press Enter for 1]: " CT || CT=""; [ -n "$CT" ] || CT=1
    case "$CT" in 1|2) break ;; esac
  done
  if [ "$CT" = "2" ]; then
    "$VPY" -I "$ROOT/tools/make_oscal.py" "$MYMOD" "$MYMODOS" "$BACKUPS/ONSCREEN_POINTS.bin" || exit 1
    FWFILE="$MYMODOS"; CALNOTE="on-screen calibration"
    say; say "  Using the on-screen calibration build."
  else
    "$VPY" -I "$ROOT/tools/make_percal.py" "$MYMOD" "$MYMODPC" || exit 1
    "$VPY" -I "$ROOT/tools/aotimer.py" "$MYMODPC" || exit 1
    FWFILE="$MYMODPC"; CALNOTE="per-chamber, see tools/per_chamber_calibration.txt"
    say; say "  Using per-chamber calibration."
  fi
  ask_max || exit 1
  say; say "  Heat level: $LEVEL ($MAXC C)"
  say; say "  The flasher will show a safety warning. Type 1 and press Enter to flash."; say
  if "$VPY" -I "$FLASHER" write "$FWFILE"; then
    printf '%s | kit %s | step 4 flash mod | %s %s C | calibration %s | board %s | backup check %s | RESULT OK, verified\n' \
      "$(stamp)" "$KITVER" "$LEVEL" "$MAXC" "$CALNOTE" "$BOARD" "$STATUS" >> "$FLASHLOG"
    say; line; ok "  [OK] SUCCESS - $LEVEL ($MAXC C) IS ON THE DRYER AND VERIFIED."
    say "  Unplug the ST-Link, remove the 4 wires, put the dryer back together,"
    say "  then do the first test run (see GUIDE.html)."; line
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
  checklist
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
      . "$TMPDIR/board.sh"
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

# ---------------------------------------------------------------- 7 calibrate
cmd_calibrate() {
  need_setup
  line; say "  STEP 7 - PER-CHAMBER CALIBRATION HELPER  (optional, no hardware)"; line
  say "  How to measure: \"CALIBRATION - DMM and K-type method.html\""
  say "  Your editor opens tools/calibration_points.csv. Replace the example"
  say "  readings with yours, save, and close the editor to continue."; say
  pause
  "${EDITOR:-nano}" "$ROOT/tools/calibration_points.csv"
  say; say " Calculating..."
  if "$VPY" -I "$ROOT/tools/fit_calibration.py" "$ROOT/tools/calibration_points.csv"; then
    say; ok "  [OK] Saved. Run  bash fauxpi.sh flash  and choose per-chamber."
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

menu() {
  while :; do
    say; line; say "  FAUX PI $KITVER - Linux   by OzarkVigilanceCommittee"; line
    status; say
    say "    1  Setup (once)            5  Restore factory firmware"
    say "    2  Test connection         6  Make test report"
    say "    3  Back up + check         7  Per-chamber calibration helper"
    say "    4  Flash the mod"
    say "    g  Guided: steps 1-4 in order, stopping at the first [X]"
    say "    q  Quit"
    read -r -p "  Choose: " c || exit 0
    case "$c" in
      1) runstep cmd_setup ;; 2) runstep cmd_test ;; 3) runstep cmd_backup ;; 4) runstep cmd_flash ;;
      5) runstep cmd_restore ;; 6) runstep cmd_report ;; 7) runstep cmd_calibrate ;;
      g|G) guided || { say; warn "  Guided stopped. Choose g again, or that step's number, to carry on."; } ;;
      q|Q) exit 0 ;;
      *) continue ;;
    esac
    say; pause
  done
}

case "${1:-}" in
  setup) cmd_setup ;; test) cmd_test ;; backup) cmd_backup ;; flash) cmd_flash ;;
  restore) cmd_restore ;; report) cmd_report ;; calibrate) cmd_calibrate ;;
  "") menu ;;
  *) say "Usage: bash fauxpi.sh [setup|test|backup|flash|restore|report|calibrate]"; exit 2 ;;
esac
