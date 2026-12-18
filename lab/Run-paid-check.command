#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
root="$PWD"
bundle="$root/lab/vm/runtime/ANOSLabCheck.app"
binary="$bundle/Contents/MacOS/ANOSLabCheck"
mkdir -p "$bundle/Contents/MacOS"
if [[ ! -x "$binary" || lab/paid-check.swift -nt "$binary" ]]; then
    swiftc -module-cache-path "${TMPDIR:-/tmp}/anos-swift-module-cache" lab/paid-check.swift -o "$binary"
fi
cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>ANOSLabCheck</string>
<key>CFBundleIdentifier</key><string>local.anos.lab-check</string>
<key>CFBundleName</key><string>ANOS Lab Check</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
open -n "$bundle" --args "$root" "$@"
