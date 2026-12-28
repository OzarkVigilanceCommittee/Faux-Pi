# Rules for coding agents

Faux Pi is a firmware kit for a heated appliance, the Creality Space Pi X4 Lite filament dryer (DB-06).
A mistake here can destroy a chip or overheat a chamber. Read this page before you change anything.
[CONTRIBUTING](docs/CONTRIBUTING.md) has the rules for everyone.

## Safety rules

1. **NO 5V.** Nothing connects to the ST-Link's 5V pin. Never remove, soften or move a NO 5V warning.
   Keep the check that stops above 3.6 V.
2. **Don't flash or heat a real dryer** unless its owner asks for that exact step. Tests use a fake ST-Link
   or the emulator.
3. **Keep the protections:** the heater stop at 140 °C, the sensor and lid checks, and the safety stops.
4. **Check before you write.** Every patch compares the bytes already there and stops if they differ. Step 3
   refuses firmware it doesn't recognize. Keep it that way.
5. **An emulator pass is not a dryer pass.** Say which one you ran. New dryer firmware ships only after it
   passes on the maintainer's dryer.

## Never commit

- Creality firmware, chip dumps or anything from a `backups` folder. `.bin` and `.hex` files are blocked.
- Names, email addresses, serial numbers, or paths with a user name in them.
- Virtual environments, caches or logs.

## Where things are

| Folder | What's in it |
| --- | --- |
| `Faux Pi.bat`, `fauxpi.sh` | The menu people start, on Windows and on Linux or macOS |
| `tools/`, `tools/steps/` | The Python and batch files behind each step |
| `J26 USB logger/` | The optional J26 log, commands and updates |
| `firmware/` | The kit's own C code for the dryer: heater control (`cc2`), safety stops (`guard`), J26 updater (`updater`) |
| `dev/` | Python: patch source, build scripts, emulator and tests; [dev/README.txt](dev/README.txt) explains each file |
| `dev/docs-src/` | The text of the PDF documents |
| `desktop/` | The Mac and Windows apps around the kit; [desktop/README.md](desktop/README.md) explains it |

Some files are generated. Change the source, then run its script:

- `tools/oscal.py`, `aotimer.py`, `steadyheat.py`, `safetystops.py`, `uartstat.py`, `j26cmd.py` and
  `j26updater.py` come from the `dev/gen_*_module.py` scripts.
- The J26 scripts need `DFK_FACTORY` set to your own factory backup. `gen_ao_module.py` drops the copyright
  line, so put it back. Look at `git diff` after every run.
- The PDFs come from the guides (`.md`) and `dev/docs-src/`, through `python dev/make_doc_pdfs.py`.

## Set up

- To run the kit: `bash fauxpi.sh setup`, or step 1 in `Faux Pi.bat`. It installs `requirements.txt`.
- To work on firmware or documents: Python 3.12 or 3.13 and `pip install -r requirements-dev.txt`. Building the
  C code also needs `gcc` and `arm-none-eabi-gcc`.
- The emulator tests need your own dryer's factory backup. None is included.

## Check before you push

```
python dev/ci/run_tests.py --no-setup
python dev/ci/docs_lint.py
python dev/ci/bat_lint.py
```

- Leave out `--no-setup` if you changed setup or a requirements file.
- A firmware change needs a matching test in `dev/`.
- `.bat` files use CRLF line endings; `fauxpi.sh` uses LF.
- After any change to a kit file, update its line in `SHA256SUMS.txt`.
- Never skip or weaken a test to make it pass.

## Changes and pull requests

- One subject per pull request, and no unrelated clean-up.
- Say what you tested, on what, and what you didn't test.
- Give a new pyOCD version its own pull request, tested on a real dryer before release.
- Ask the maintainer before you change heat limits, safety stops, the update code or the test setup.
