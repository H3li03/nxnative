#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/dist"
if [ "$#" -gt 0 ]; then OUT="$1"; fi
mkdir -p "$OUT"
APP="$OUT/MacTal Gear Builder.app"
ZIP="$OUT/MacTal-Gear-Builder-v1.1-arm64.zip"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
echo "Compiling MacTal Gear Builder 1.1 (Apple Silicon)..."
xcrun swiftc -O -parse-as-library -target arm64-apple-macos14.0 \
    -framework SwiftUI -framework AppKit -framework UniformTypeIdentifiers \
    "$HERE/Builder.swift" -o "$APP/Contents/MacOS/MacTalGearBuilder"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
    <key>CFBundleDevelopmentRegion</key><string>en</string>
    <key>CFBundleExecutable</key><string>MacTalGearBuilder</string>
    <key>CFBundleIdentifier</key><string>io.mactalgear.builder</string>
    <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
    <key>CFBundleName</key><string>MacTal Gear Builder</string>
    <key>CFBundleDisplayName</key><string>MacTal Gear Builder</string>
    <key>CFBundleIconFile</key><string>MacTalGear.icns</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>1.1</string>
    <key>CFBundleVersion</key><string>11</string>
    <key>LSMinimumSystemVersion</key><string>14.0</string>
    <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cp "$HERE/MacTalGear.icns" "$APP/Contents/Resources/MacTalGear.icns"
# Remove Finder metadata and resource forks before signing the generated bundle.
xattr -cr "$APP"
codesign --force --sign - "$APP"
rm -f "$ZIP"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$ZIP"
echo "Application: $APP"
echo "ZIP: $ZIP"
