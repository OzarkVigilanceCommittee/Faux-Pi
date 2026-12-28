# Contributing

Thanks for helping test Faux Pi.

- **Test results:** run step 6 and open **New issue › Test report** and drag in
  `TEST REPORT.txt`; the form asks for your kit version, heat level and calibration option. Never attach anything from your `backups` folder: that is your
  dryer's own firmware.
- **Problems:** open an issue with the *Problem* template. Include the step, the
  `[X]` or `STOP` message (a screenshot is best), any error code (E1, E2...), which
  chamber, the temperature shown and how long into the run.
- **Code changes:** keep the kit's rules: no Creality firmware in the repo, every patch
  checked before it is written, and a matching test in `dev/` for firmware changes.
  After editing a guide (`.md`) or a text in `dev/docs-src/`, run `python dev/make_doc_pdfs.py` to rebuild its PDF.
  After editing kit files, rebuild `SHA256SUMS.txt`.
- **Docs and wording:** `python dev/ci/docs_lint.py` checks the writing rules (NO 5V first,
  claim wording, step order, box headers, on-screen colors, US spelling, privacy); they are
  listed at the top of the script.
- **Tests:** every push runs `dev/ci/run_tests.py` on Windows, Linux and macOS, with
  the oldest and newest Python that setup accepts on Windows and Linux (see
  `.github/workflows/kit-tests.yml`). Run it yourself with
  `python dev/ci/run_tests.py --no-setup` once setup is done; it uses a simulated ST-Link, so no
  hardware is needed.
