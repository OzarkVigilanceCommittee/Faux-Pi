#!/bin/bash
# Builds "build/Faux Pi.app" (universal, unsigned). DEBUG=1 lets FAUXPI_* test settings through.
set -euo pipefail; cd "$(dirname "$0")/.."; VERSION="$(cat VERSION)"; if [ -f signing.env ]; then . ./signing.env; fi; MIN=14.0; B=build; A="$B/Faux Pi.app"; C="$A/Contents"
rm -rf "$A"; mkdir -p "$C/MacOS" "$C/Resources/engine" "$C/Resources/licenses" "$B/bin"
for arch in arm64 x86_64; do
  xcrun swiftc -parse-as-library -O -swift-version 5 ${DEBUG:+-D DEBUG} -target $arch-apple-macos$MIN app/*.swift -o "$B/bin/$arch"
done
lipo -create "$B/bin/arm64" "$B/bin/x86_64" -output "$C/MacOS/Faux Pi"
R="$C/Resources"; cp engine/*.py "$R/engine/"; cp -R web "$R/web"; cp -R "$B/kit" "$B/docs" "$B/photos" "$B/pack" "$R/"; cp "$B/kit-manifest.json" "$B/kit-version.txt" "$R/"
rm -rf "$R/photos/photos" "$R/docs/SCHOOL LAB EDITION" "$R/docs/START HERE.pdf" "$R/docs/J26 TOOLS ON MAC AND LINUX.pdf"
mkdir -p "$R/runtime"; for arch in arm64 x86_64; do cp -R "$B/runtime/$arch" "$R/runtime/$arch"; done
# Python must never write its cache into a signed app: compile everything now, and check nothing by date.
for arch in arm64 x86_64; do "$R/runtime/$arch/bin/python3.12" -I -m compileall -q -f --invalidation-mode unchecked-hash -s "$PWD/$R" "$R/runtime/$arch/lib/python3.12" "$R/engine" >/dev/null || true; done
[ -x "$B/openocd/arm64/bin/openocd" ] || scripts/build-openocd.sh
cp -R "$B/openocd" "$R/openocd"; cp "$B/openocd/SOURCE.txt" "$R/licenses/OpenOCD (GPL) - source.txt"
cp "$B/docs/LICENSE.txt" "$R/licenses/Faux Pi - code (MIT).txt"; cp "$B/docs/LICENSE-DOCS.txt" "$R/licenses/Faux Pi - documents (CC BY 4.0).txt"; cp "$B/docs/NOTICE.txt" "$R/licenses/Faux Pi - notice.txt"
cp "$B/docs/THIRD-PARTY NOTICES.txt" "$R/licenses/"; cp web/vendor/LICENSE-three.txt "$R/licenses/three.js (MIT).txt"; [ -d licenses ] && cp licenses/* "$R/licenses/"
I="$B/icon.iconset"; rm -rf "$I"; mkdir -p "$I"; L="$B/release/FauxPi-Beta/branding/logo/C-dial"
xcrun swift scripts/icon.swift "$L-1024.png" "$B/icon.png" >/dev/null
for s in 16 32 128 256 512; do sips -z $s $s "$B/icon.png" --out "$I/icon_${s}x$s.png" >/dev/null; sips -z $((s*2)) $((s*2)) "$B/icon.png" --out "$I/icon_${s}x$s@2x.png" >/dev/null; done
iconutil -c icns "$I" -o "$R/AppIcon.icns"
cat > "$C/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict>
<key>CFBundleName</key><string>Faux Pi</string><key>CFBundleDisplayName</key><string>Faux Pi</string><key>CFBundleIdentifier</key><string>${APP_ID:-org.fauxpi.mac}</string>
<key>CFBundleExecutable</key><string>Faux Pi</string><key>CFBundleIconFile</key><string>AppIcon</string><key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$VERSION</string><key>CFBundleVersion</key><string>$VERSION</string><key>LSMinimumSystemVersion</key><string>$MIN</string>
<key>LSApplicationCategoryType</key><string>public.app-category.utilities</string><key>NSHighResolutionCapable</key><true/>
<key>NSHumanReadableCopyright</key><string>A Mac fork of Faux Pi by OzarkVigilanceCommittee, used with permission. Not affiliated with Creality.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict></dict></plist>
P
plutil -lint "$C/Info.plist" >/dev/null; echo "Built $A $VERSION ($(du -sh "$A" | cut -f1))"
