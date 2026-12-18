#!/bin/sh
# Debian bug #1153873: Chromium exports i965 surfaces before their first decode.
set -eu
if [ "$(uname -s):$(uname -m)" != Linux:x86_64 ]; then
    echo 'Run on Debian amd64 with the intel-vaapi-driver build dependencies installed.' >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
output=${1:-"$root/image/out/i965"}
mkdir -p "$output"
output=$(realpath "$output")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
cd "$work"
base=https://deb.debian.org/debian/pool/main/i/intel-vaapi-driver
curl -fL "$base/intel-vaapi-driver_2.4.1+dfsg1-2.dsc" -o source.dsc
curl -fL "$base/intel-vaapi-driver_2.4.1+dfsg1.orig.tar.xz" -o intel-vaapi-driver_2.4.1+dfsg1.orig.tar.xz
curl -fL "$base/intel-vaapi-driver_2.4.1+dfsg1-2.debian.tar.xz" -o intel-vaapi-driver_2.4.1+dfsg1-2.debian.tar.xz
sha256sum -c <<'EOF'
83c3a530787e767f7f52f4c1b369d3d49c0fef53b65d5409449f70ddf68e6498  source.dsc
c684a2190d826b032b58743a563af385c906be6d79c74aac629274cf180fd558  intel-vaapi-driver_2.4.1+dfsg1.orig.tar.xz
b17a409a1ee0f154c114b030ab377a47c2f2098dc3f823408f7a3db9bb32cf45  intel-vaapi-driver_2.4.1+dfsg1-2.debian.tar.xz
EOF
printf '%s  %s\n' f4e1e6e67f01212d59bd9d83e3a32c2d8bf8d6ce038f33f1d4c367f5044261b0 "$root/image/patches/i965-export-surface-allocate.patch" | sha256sum -c -
dpkg-source --no-check -x source.dsc source
cd source
cp "$root/image/patches/i965-export-surface-allocate.patch" debian/patches/0006-ExportSurfaceHandle-allocate-bo.patch
printf '%s\n' 0006-ExportSurfaceHandle-allocate-bo.patch >> debian/patches/series
# dpkg-source applied the distribution patches. Check the added patch strictly.
patch --dry-run --fuzz=0 -p1 < debian/patches/0006-ExportSurfaceHandle-allocate-bo.patch
cat > "$work/changelog" <<'EOF'
intel-vaapi-driver (2.4.1+dfsg1-2+anos1) trixie; urgency=medium

  * Allocate backing storage before exporting unused YUV420 surfaces (#1153873).

 -- ANOS Lab <anos@localhost>  Fri, 11 Dec 2026 07:00:00 +0000

EOF
cat debian/changelog >> "$work/changelog"
cp "$work/changelog" debian/changelog
dpkg-buildpackage -us -uc -b --jobs=4 > "$output/build.log" 2>&1 || { tail -n 60 "$output/build.log" >&2; exit 1; }
cp ../i965-va-driver_2.4.1+dfsg1-2+anos1_amd64.deb ../*.buildinfo ../*.changes "$output/"
cd "$output"
sha256sum i965-va-driver_2.4.1+dfsg1-2+anos1_amd64.deb > SHA256SUMS
