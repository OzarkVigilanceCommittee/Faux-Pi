# Zadig 2.9 (third-party component)

**Zadig is a separate program by Pete Batard / Akeo Consulting, licensed under
the GNU General Public License v3 (GPL-3.0). It is not part of the Dryer Flash
Kit and is not covered by the kit's MIT licence.** It is included unmodified,
for convenience only, to install the WinUSB driver for the ST-Link on Windows.
The kit never runs it automatically; you start it yourself if step 2 can't find
the ST-Link.

| File | What it is |
|---|---|
| `zadig-2.9.exe` | Official release, unmodified. File version 2.9.788, Authenticode-signed by Akeo Consulting. |
| `libwdi-v1.5.1-source.zip` | Corresponding source: `git archive` of [pbatard/libwdi](https://github.com/pbatard/libwdi) tag `v1.5.1`, commit `9b23b82a2dd1cbffc16d46c212f92c6bf8c0c602`. Zadig's own code is in `examples/` (`zadig*.c`, GPL-3.0); the libwdi library is LGPL-3.0. |
| `COPYING` | GNU General Public License v3, from that repository. |
| `COPYING-LGPL` | GNU Lesser General Public License v3, from that repository. |
| `SHA256SUMS.txt` | SHA-256 checksums of the files in this folder. |

## Where it came from

- Binary: <https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe>  
  SHA-256 `4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b`
- Source: <https://github.com/pbatard/libwdi/tree/v1.5.1>
- Website: <https://zadig.akeo.ie>

The release executable also carries USB driver packages (WinUSB, libusb-win32,
libusbK) that the libwdi build obtains separately; those are separate works under
their own licences and are not in this source archive. Build instructions:
<https://github.com/pbatard/libwdi/wiki>.

## Verify

Windows (PowerShell, in this folder):

```powershell
Get-FileHash zadig-2.9.exe -Algorithm SHA256
Get-AuthenticodeSignature zadig-2.9.exe | Format-List Status, SignerCertificate
```

Linux / macOS: `sha256sum -c SHA256SUMS.txt`

## Using it with the kit

Only if step 2 says it can't see the ST-Link (and another USB port didn't help):
double-click `zadig-2.9.exe`, choose **Options → List All Devices**, pick
**STM32 STLink** (not your mouse or keyboard), make sure the target driver is
**WinUSB**, click **Install/Replace Driver**, then unplug and replug the ST-Link
and run step 2 again. Linux doesn't need Zadig.
