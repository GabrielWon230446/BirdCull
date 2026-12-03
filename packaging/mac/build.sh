#!/bin/bash
# Build BirdCull.app and its DMG on a Mac with Apple silicon. Run from the repository root, in a Python
# 3.11 environment with packaging/mac/requirements.txt installed, after `python -m birdcull setup`, with
# data/species and the fonts in place (the same inputs as the Windows build):
#
#   packaging/mac/build.sh [output folder]        (default: dist-mac)
#
# 1. PyInstaller (packaging/BirdCull.spec) makes BirdCull.app
# 2. LSMinimumSystemVersion is raised to the newest macOS any bundled library was built for
# 3. the whole app is signed ad hoc (no Apple Developer ID: not notarized, see README.txt in the DMG) and
#    the signature verified
# 4. BirdCull-<version>-mac-arm64.dmg: the app, a link to Applications and the read-me
set -euo pipefail

OUT="${1:-dist-mac}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT"
[ "$(uname -m)" = "arm64" ] || { echo "build on Apple silicon (arm64): PyTorch has no Intel Mac builds"; exit 1; }
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' birdcull/gui/app.py)"
APP="$OUT/BirdCull.app"

echo "== PyInstaller ($VERSION)"
rm -rf "$APP" build-mac
pyinstaller packaging/BirdCull.spec --noconfirm --distpath "$OUT" --workpath build-mac

echo "== minimum macOS"
# every Mach-O file says which macOS it was built for (LC_BUILD_VERSION minos, or LC_VERSION_MIN_MACOSX in
# older ones); the app needs the newest. otool fails on files that are not Mach-O: its exit status is ignored
mins() {
  find "$APP/Contents" -type f \( -name '*.dylib' -o -name '*.so' -o -perm -u+x \) -print0 \
    | (xargs -0 -n 50 otool -l 2>/dev/null || true) \
    | awk '/^[^ \t].*:$/ {f=$0} /LC_BUILD_VERSION/ {b=1} /LC_VERSION_MIN_MACOSX/ {v=1}
           b && $1 == "minos" {print $2, f; b=0} v && $1 == "version" {print $2, f; v=0}'
}
mins > "$OUT/minos.txt"
MINOS="$(awk '{print $1}' "$OUT/minos.txt" | sort -t. -k1,1n -k2,2n | tail -1)"
MINOS="${MINOS:-12.0}"
/usr/libexec/PlistBuddy -c "Set :LSMinimumSystemVersion $MINOS" "$APP/Contents/Info.plist"
echo "LSMinimumSystemVersion $MINOS ($(wc -l < "$OUT/minos.txt") Mach-O files checked), asked for by:"
awk -v m="$MINOS" '$1 == m && n < 5 {print "  " $2; n++}' "$OUT/minos.txt"

echo "== sign (ad hoc) and verify"
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"

echo "== DMG"
STAGE="$(mktemp -d)"
ditto "$APP" "$STAGE/BirdCull.app"
ln -s /Applications "$STAGE/Applications"
sed -e "s/{version}/$VERSION/g" -e "s/{minos}/$MINOS/g" "$HERE/README.txt" > "$STAGE/README.txt"
DMG="$OUT/BirdCull-$VERSION-mac-arm64.dmg"
rm -f "$DMG"
hdiutil create -volname "BirdCull $VERSION" -srcfolder "$STAGE" -fs HFS+ -format ULMO -ov "$DMG"
rm -rf "$STAGE"
shasum -a 256 "$DMG" | tee "$DMG.sha256"
du -sh "$APP" "$DMG"
