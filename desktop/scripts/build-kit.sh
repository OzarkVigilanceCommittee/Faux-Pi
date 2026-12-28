#!/bin/bash
# Takes the official release zip, checks it, and lays out what the app needs in build/kit*.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; DL="$ROOT/vendor/dl"; B="$ROOT/build"
TAG=v8.15.1-beta; ZIP=FauxPi-V8.15.1b.zip; SUM=11970af160b405b276e7374498b9e0c10eb7bee354a48fe25a1c9ae33447d42b      # for a new kit also change COMMIT in check_kit.py
PACK=GigaDevice.GD32F30x_DFP.2.2.1.pack; PSUM=640b4867d3c6e7e799c89cb78935ec1412021e00b210e5ed73d0a030ace7f9d5
mkdir -p "$DL"
[ -f "$DL/$ZIP" ] || curl -fL -o "$DL/$ZIP" "https://github.com/OzarkVigilanceCommittee/Faux-Pi/releases/download/$TAG/$ZIP"
[ -f "$DL/$PACK" ] || curl -fL -o "$DL/$PACK" "https://gd32mcu.com/data/documents/pack/$PACK"
echo "$SUM  $DL/$ZIP" | shasum -a 256 -c -; echo "$PSUM  $DL/$PACK" | shasum -a 256 -c -
rm -rf "$B/release" "$B/kit" "$B/docs" "$B/pack" "$B/photos"; mkdir -p "$B/release" "$B/kit" "$B/docs" "$B/pack"
unzip -q "$DL/$ZIP" -d "$B/release"; R="$B/release/FauxPi-Beta"
cp "$DL/$PACK" "$B/pack/GigaDevice.GD32F30x_DFP.pack"
# tools, unchanged. Left out: Windows launchers, Zadig, the menu this app replaces, test code.
(cd "$R" && find tools "J26 USB logger/laptop" -type f \( -name '*.py' -o -name '*.txt' -o -name '*.html' -o -name '*.csv' -o -name '*.js' -o -name '*.bin' \) -print0 | cpio -0pdm --quiet "$B/kit")
sed -n 's/^set "KITVER=\([^"]*\)".*/\1/p' "$R/tools/common.bat" | tr -d '\r' > "$B/kit-version.txt"
[ -s "$B/kit-version.txt" ]
cp "$R"/*.pdf "$R"/LICENSE*.txt "$R"/NOTICE.txt "$R/THIRD-PARTY NOTICES.txt" "$B/docs/"
cp "$R/docs/WHAT THIS KIT CHANGES.pdf" "$B/docs/"; cp -R "$R/SCHOOL LAB EDITION" "$B/docs/"; rm -f "$B/docs/SCHOOL LAB EDITION"/*.md
cp "$R/J26 USB logger/J26 TOOLS ON MAC AND LINUX.pdf" "$B/docs/"; cp -R "$R/photos" "$B/photos"
python3 -I "$ROOT/scripts/check_kit.py"          # every file against the original repo, not against the zip's own list
python3 -I - "$B" <<'PY'
import hashlib,json,os,sys
b=sys.argv[1]; kit=os.path.join(b,"kit")
m={os.path.relpath(os.path.join(d,f),kit):hashlib.sha256(open(os.path.join(d,f),"rb").read()).hexdigest() for d,_,fs in os.walk(kit) for f in fs}
json.dump(m,open(os.path.join(b,"kit-manifest.json"),"w"),indent=0,sort_keys=True)
PY
echo "kit $(cat "$B/kit-version.txt")"
