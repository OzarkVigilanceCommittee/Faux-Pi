#!/bin/bash
# Assembles build/openocd/{arm64,x86_64}: xPack OpenOCD, the second way to reach the chip (engine/openocd_link.py).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; DL="$ROOT/vendor/dl/openocd"; OUT="$ROOT/build/openocd"; V=0.12.0-7
sum_of() { case "$1" in
  arm64) echo 667342c086984f3e5a55b4e0d5f711add13fb04de040fca493303000e6c19327 ;;
  x64)   echo 668ad25350103a4357e11629ec833eae5982e973889ce25bad0c2963e37fa8bf ;; esac; }
mkdir -p "$DL"; rm -rf "$OUT"
for pair in arm64:arm64 x86_64:x64; do
  arch=${pair%%:*}; x=${pair##*:}; tgz="$DL/xpack-openocd-$V-darwin-$x.tar.gz"
  [ -f "$tgz" ] || curl -fL -o "$tgz" "https://github.com/xpack-dev-tools/openocd-xpack/releases/download/v$V/$(basename "$tgz")"
  echo "$(sum_of $x)  $tgz" | shasum -a 256 -c -
  mkdir -p "$OUT/$arch"; tar -xzf "$tgz" -C "$OUT/$arch" --strip-components 1
  # keep the program, its libraries, its licenses, and only the settings for ST-Links and chips
  rm -rf "$OUT/$arch"/openocd/{OpenULINK,angie,contrib}
  find "$OUT/$arch/openocd/scripts" -mindepth 1 -maxdepth 1 -type d ! -name interface ! -name target -exec rm -rf {} +
done
rm -rf "$OUT/x86_64/distro-info"   # same licenses as arm64
cat > "$OUT/SOURCE.txt" <<T
OpenOCD 0.12.0, built by the xPack project (release $V), included unmodified except for new signatures.
It is a separate program under the GNU GPL, version 2 or later. License texts: arm64/distro-info/licenses.
Program:     https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v$V
Source code: https://github.com/xpack-dev-tools/openocd-xpack/tree/v$V (build scripts, with links to every source archive)
             https://sourceforge.net/projects/openocd/files/openocd/0.12.0/
T
du -sh "$OUT"
