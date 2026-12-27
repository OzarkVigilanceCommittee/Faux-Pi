#!/bin/bash
# Takes the official release zip, checks it, and lays out what the app needs in build/kit*.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; DL="$ROOT/vendor/dl"; B="$ROOT/build"
TAG=v8.15-beta; ZIP=FauxPi-V8.15b.zip; SUM=1915ee03f9b8b2b5f4d8cc0b6ff3923cb5b69abf57a875802e9f1949da784bfa
PACK=GigaDevice.GD32F30x_DFP.2.2.1.pack; PSUM=640b4867d3c6e7e799c89cb78935ec1412021e00b210e5ed73d0a030ace7f9d5
mkdir -p "$DL"
[ -f "$DL/$ZIP" ] || curl -fL -o "$DL/$ZIP" "https://github.com/OzarkVigilanceCommittee/Faux-Pi/releases/download/$TAG/$ZIP"
[ -f "$DL/$PACK" ] || curl -fL -o "$DL/$PACK" "https://gd32mcu.com/data/documents/pack/$PACK"
echo "$SUM  $DL/$ZIP" | shasum -a 256 -c -; echo "$PSUM  $DL/$PACK" | shasum -a 256 -c -
rm -rf "$B/release" "$B/kit" "$B/docs" "$B/pack"; mkdir -p "$B/release" "$B/kit" "$B/docs" "$B/pack"
unzip -q "$DL/$ZIP" -d "$B/release"; R="$B/release/FauxPi-Beta"
cp "$DL/$PACK" "$B/pack/GigaDevice.GD32F30x_DFP.pack"
# tools, unchanged. Left out: Windows launchers, Zadig, the menu this app replaces, test code.
(cd "$R" && find tools "J26 USB logger/laptop" -type f \( -name '*.py' -o -name '*.txt' -o -name '*.html' -o -name '*.csv' -o -name '*.js' -o -name '*.bin' \) -print0 | cpio -0pdm --quiet "$B/kit")
sed -n 's/^set "KITVER=\([^"]*\)".*/\1/p' "$R/tools/common.bat" | tr -d '\r' > "$B/kit-version.txt"
[ -s "$B/kit-version.txt" ]
cp "$R"/*.pdf "$R"/LICENSE*.txt "$R"/NOTICE.txt "$R/THIRD-PARTY NOTICES.txt" "$B/docs/"
cp "$R/docs/WHAT THIS KIT CHANGES.pdf" "$B/docs/"; cp -R "$R/SCHOOL LAB EDITION" "$B/docs/"; rm -f "$B/docs/SCHOOL LAB EDITION"/*.md
cp "$R/J26 USB logger/J26 TOOLS ON MAC AND LINUX.pdf" "$B/docs/"; cp -R "$R/photos" "$B/photos"
python3 -I - "$B" "$R" <<'PY'
import hashlib,json,os,sys
b,r=sys.argv[1:]; kit=os.path.join(b,"kit"); m={}
sums={}
for l in open(os.path.join(r,"SHA256SUMS.txt"),encoding="utf-8"):
    p=l.strip().split(None,1)
    if len(p)==2 and len(p[0])==64: sums[p[1].lstrip("*").replace("\\","/").removeprefix("./")]=p[0].lower()
bad=[]
for d,_,fs in os.walk(kit):
    for f in fs:
        rel=os.path.relpath(os.path.join(d,f),kit); m[rel]=hashlib.sha256(open(os.path.join(d,f),"rb").read()).hexdigest()
        if sums.get(rel)!=m[rel]: bad.append(rel)
json.dump(m,open(os.path.join(b,"kit-manifest.json"),"w"),indent=0,sort_keys=True)
print(len(m),"kit files; not matching the author's SHA256SUMS:",bad)
sys.exit(1 if bad else 0)
PY
echo "kit $(cat "$B/kit-version.txt")"
