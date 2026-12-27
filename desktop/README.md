# Faux Pi for Mac

> [!CAUTION]
> **NO 5V.** Nothing connects to the ST-Link's 5V pin. It destroys the dryer's chip for good.
> The app asks for a multimeter reading first and stops above 3.6 V, as the kit does.

A Mac app around the Faux Pi kit: one window instead of the menu in `fauxpi.sh`. The kit's own Python tools run
inside it, unchanged, and are checked against `SHA256SUMS.txt` when the app is built.

**Tested only with the fake ST-Link in `dev/ci/mock_pyocd.py`. It has never been run on a real ST-Link or dryer.**

## What it adds

- The steps in one window, with a menu for the temperature limit
- A 3D guide for opening the dryer and wiring J25
- The tools' messages in plain English, with the full log one click away
- A second way to reach the chip (OpenOCD) when pyOCD can't. It can read and write only the main flash, and
  every write is read back and compared.

The heater limit command (`/elemlimit`) and the phone page are left out of the app.

## Folders

| Folder | What's in it |
| --- | --- |
| `app/` | The Mac window (SwiftUI) |
| `engine/` | Runs the kit's tools in the same order as `fauxpi.sh`, and explains what they say |
| `web/` | The 3D guide (three.js) |
| `scripts/` | Build scripts |
| `tests/` | Tests. `test_order.py` compares the app's commands with `fauxpi.sh`, step by step |

## Build

On a Mac with Xcode, from this folder. The first two scripts download the parts and check their checksums.

```
scripts/build-runtime.sh
scripts/build-kit.sh
scripts/build-app.sh
```

This makes `build/Faux Pi.app`, unsigned. `scripts/release.sh` also signs it and sends it to Apple, and needs a
Developer ID certificate. The start of that file lists the settings.

`build-kit.sh` takes the kit from a release, not from this folder. For a new kit, change the tag and checksum at the
top of that script.

## Tests

```
for t in explain steps order link; do python3 tests/test_$t.py; done
```

## Version

The kit's version plus one digit for the app: 8.15.1 is the first app for V8.15(b).

## Other people's work in this folder

- **three.js** in `web/vendor/`, MIT. License text: `web/vendor/LICENSE-three.txt`.
- **OpenOCD** isn't in this folder. `scripts/build-openocd.sh` downloads the
  [xPack build](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7) and puts it in the app as a
  separate program, with its GPL license texts and a link to its source.
