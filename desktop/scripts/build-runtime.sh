#!/bin/bash
# Assembles build/runtime/{arm64,x86_64}: a private Python 3.12 + pyOCD for each kind of Mac,
# and build/pack: the GigaDevice chip support pack. Inputs are cached in vendor/dl.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; DL="$ROOT/vendor/dl"; OUT="$ROOT/build/runtime"
PBS_TAG=20261215; PY=3.12.16
mkdir -p "$DL"
sum_of() { case "$1" in
  aarch64) echo 608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255 ;;
  x86_64)  echo c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995 ;; esac; }
rm -rf "$OUT"; mkdir -p "$OUT"
for pair in arm64:aarch64 x86_64:x86_64; do
  arch=${pair%%:*}; pbs=${pair##*:}
  tgz="$DL/cpython-$PY+$PBS_TAG-$pbs-apple-darwin-install_only_stripped.tar.gz"
  [ -f "$tgz" ] || curl -fL -o "$tgz" "https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/$(basename "$tgz" | sed 's/+/%2B/')"
  echo "$(sum_of $pbs)  $tgz" | shasum -a 256 -c -
  if [ $arch = arm64 ]; then plats=(macosx_11_0_arm64 macosx_10_12_universal2 macosx_10_9_universal2)
  else plats=(macosx_10_15_x86_64 macosx_10_13_x86_64 macosx_10_12_universal2 macosx_10_9_x86_64 macosx_10_9_universal2); fi
  args=(); for p in "${plats[@]}"; do args+=(--platform "$p"); done
  # every time, also with a full cache: pip checks each package against its hash
  W="$DL/wheels-$arch"; NEW="$W.new"; rm -rf "$NEW"; mkdir -p "$W"
  python3 -m pip download -q --no-deps --require-hashes --only-binary=:all: --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none "${args[@]}" -d "$NEW" -r "$ROOT/scripts/requirements.txt"
  rm -rf "$W"; mv "$NEW" "$W"
  mkdir -p "$OUT/$arch"; tar -xzf "$tgz" -C "$OUT/$arch" --strip-components 1
  lib="$OUT/$arch/lib/python3.12"; site="$lib/site-packages"
  rm -rf "$site"/*
  for w in "$DL/wheels-$arch"/*.whl; do unzip -qo "$w" -d "$site"; done
  # not needed at run time
  rm -rf "$lib"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data,config-3.12-darwin} "$lib"/turtle.py \
         "$OUT/$arch"/{include,share} "$OUT/$arch"/lib/{tcl*,tk*,itcl*,thread*,libtcl*,libtk*,pkgconfig} "$lib"/lib-dynload/_tkinter* "$lib"/lib-dynload/_test*
  find "$OUT/$arch/bin" -mindepth 1 ! -name python3.12 -delete
  find "$site" -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +
  find "$site/capstone" "$site/libusb_package" -name '*.a' -delete 2>/dev/null || true
  # python3.12 has this built in and nothing links to it; 12 MB each
  rm -f "$OUT/$arch"/lib/libpython3.12.*
  # chip descriptions for pyOCD's built-in chips only; the dryer's chip comes from build/pack. 15 MB each
  rm -f "$site/pyocd/debug/svd/svd_data.zip"
  # never write .pyc files into the signed app
  printf 'import sys\nsys.dont_write_bytecode = True\n' > "$site/sitecustomize.py"
done
# Compile once, with pycs that are never re-checked, so nothing is written at run time.
for arch in arm64 x86_64; do
  "$OUT/$(uname -m)/bin/python3.12" -I -m compileall -q -j0 --invalidation-mode unchecked-hash "$OUT/$arch/lib/python3.12" || true
done
du -sh "$OUT"/*
