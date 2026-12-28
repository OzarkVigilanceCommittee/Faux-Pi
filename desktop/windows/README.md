# Faux Pi for Windows

> [!CAUTION]
> **NO 5V.** Nothing connects to the ST-Link's 5V pin. It destroys the dryer's chip for good.
> The app asks for a multimeter reading first and stops above 3.6 V, as the kit does.

The Windows version of the app in `desktop/`. It has the same steps, 3D guide and messages, and runs the same engine and
the same unchanged kit tools. The window is a native Windows app (C#, WinUI 3). Only the 3D guide is a web page inside it.

**Tested only with the fake ST-Link in `dev/ci/mock_pyocd.py`. It has never been run on a real ST-Link or dryer.**

It needs 64-bit Windows 10 (version 1809) or later. Everything it uses is in the installer, except Microsoft Edge
WebView2 for the 3D guide, which is normally part of Windows.

## Build

1. Run `scripts/build-kit.sh` on a Mac or Linux computer, and copy its `build` folder to the same place on the Windows PC.
2. On the PC, with Python 3.12 and the .NET 10 SDK, run this from the `desktop` folder:

```
python -X utf8 scripts/build_windows.py
```

3. For the installer, open `windows/installer.iss` in Inno Setup 6 and compile it.

The installer isn't signed, so Windows shows "Windows protected your PC" when it's opened.

## Tests

Run these in a Command Prompt, after the build. The first two tests run the steps against the fake ST-Link. The last one
clicks through the real window, so leave the mouse alone while it runs. `--simulator` makes a test build. Never give that one to anyone.

```
pip install uiautomation==2.0.29 pillow==12.0.0
set "APP_RES=%CD%\build\win\Faux Pi\Resources"
python -X utf8 tests/test_steps.py
python -X utf8 tests/test_safety.py
python -X utf8 scripts/build_windows.py --simulator
python -X utf8 tests/win_app.py "build/win-sim/Faux Pi/Faux Pi.exe" shots ok
```

Use `nochip` or `noprobe` in place of `ok` to see the two common failures. `whole` does a full flash on a made-up image and
closes the app in the middle of a write. Run it last, because it changes the test build.
