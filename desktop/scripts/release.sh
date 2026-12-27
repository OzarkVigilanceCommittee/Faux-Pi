#!/bin/bash
# Build, sign, notarize, staple and check. Leaves "dist/Faux Pi <version>.zip". Needs a Mac with a Developer ID certificate.
# signing.env (never committed to a public repo) sets:
#   APP_ID="com.example.fauxpi"   SIGN_ID="Developer ID Application: ..."
#   NOTARY_KEY=/path/AuthKey_X.p8   NOTARY_KEY_ID=...   NOTARY_ISSUER=...
set -euo pipefail; cd "$(dirname "$0")/.."; V="$(cat VERSION)"; A="build/Faux Pi.app"; . ./signing.env; ID="$SIGN_ID"
scripts/build-app.sh
echo "Signing"; n=0
while IFS= read -r -d '' f; do if file -b "$f" | grep -q Mach-O; then codesign -f -s "$ID" --options runtime --timestamp "$f" 2>/dev/null || { echo "couldn't sign $f"; exit 1; }; n=$((n+1)); fi; done < <(find "$A/Contents/Resources" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0)
codesign -f -s "$ID" --options runtime --timestamp "$A"; echo "Signed $n tools and the app"; codesign --verify --deep --strict "$A"
[ "${1:-}" = "--sign-only" ] && exit 0
mkdir -p dist; Z="dist/Faux Pi $V.zip"; rm -f "$Z"; ditto -c -k --keepParent "$A" "$Z"
xcrun notarytool submit "$Z" --key "$NOTARY_KEY" --key-id "$NOTARY_KEY_ID" --issuer "$NOTARY_ISSUER" --wait | grep -E 'id:|status:' | sort -u
xcrun stapler staple "$A" | tail -1; rm -f "$Z"; ditto -c -k --keepParent "$A" "$Z"; spctl -a -vv "$A" 2>&1; shasum -a 256 "$Z"
