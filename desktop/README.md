# Faux Pi for Mac

> [!CAUTION]
> **NO 5V.** Nothing connects to the ST-Link's 5V pin. It destroys the dryer's chip for good.
> The app asks for a multimeter reading first and stops above 3.6 V, as the kit does.

A Mac app around the Faux Pi kit: one window instead of the menu in `fauxpi.sh`. The kit's own Python tools run
inside it, unchanged. When the app is built, every kit file is compared with this repo's own `SHA256SUMS.txt`.

**Tested only with the fake ST-Link in `dev/ci/mock_pyocd.py`. It has never been run on a real ST-Link or dryer.**

## What it adds

- The steps in one window, with a menu for the temperature limit
- A 3D guide for opening the dryer and wiring J25
- The tools' messages in plain English, with the full log one click away
- Calibration for more than one dryer: each dryer keeps its own values, and the app asks before it would replace
  the ones on the dryer

Before every step that connects to the dryer, you type 3.3, as in the kit. The heater limit command (`/elemlimit`), the
phone page and commands from other programs (`/allow`) are left out of the app.

## Folders

| Folder | What's in it |
| --- | --- |
| `app/` | The Mac window (SwiftUI) |
| `engine/` | Runs the kit's tools in the same order as `fauxpi.sh`, and explains what they say |
| `web/` | The 3D guide (three.js) |
| `scripts/` | Build scripts |
| `tests/` | Tests. `test_order.py` compares the app's commands with `fauxpi.sh`, step by step. `test_safety.py` covers a window that closes mid-write, damaged backups, two dryers and more |

## Build

On a Mac with Xcode, from this folder. The first two scripts download the parts and check them: Python, the
chip pack and the kit by SHA-256, and every Python package against the hashes in `scripts/requirements.txt`.

```
scripts/build-runtime.sh
scripts/build-kit.sh
scripts/build-app.sh
```

This makes `build/Faux Pi.app`, unsigned. `scripts/release.sh` also signs it and sends it to Apple, and needs a
Developer ID certificate. The start of that file lists the settings.

`build-kit.sh` takes the kit from a release, not from this folder. For a new kit, change the tag and checksum at the
top of that script, and the commit in `scripts/check_kit.py`.

## Tests

```
for t in explain steps safety order; do python3 tests/test_$t.py; done
```

## Version

The kit's version plus one digit for the app: 8.15.1.1 is the first app for V8.15.1(b). (8.15.1 was the first app for V8.15(b).)

## Other people's work in this folder

- **three.js** in `web/vendor/`, MIT. License text: `web/vendor/LICENSE-three.txt`.
