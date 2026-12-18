#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    echo 'Usage: install-hiddify-core.sh ARCHIVE DESTINATION' >&2
    exit 2
fi

archive=$(realpath "$1")
target=$2
version=6.0.0
distribution=hiddify-core-linux-amd64-glibc
expected=52cd400649a454bb90e8c37a6043df57d758842d1645b93b7ad23cff338ac7c4
if [ "$(sha256sum < "$archive" | cut -d ' ' -f 1)" != "$expected" ]; then
    echo "Expected the verified $distribution archive for Hiddify Core $version" >&2
    exit 1
fi

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
trap 'exit 1' HUP INT TERM
tar -xzf "$archive" -O "$distribution/hiddify-core" > "$scratch/hiddify-core"
tar -xzf "$archive" -O "$distribution/LICENSE.md" > "$scratch/LICENSE.md"
install -D -m 755 "$scratch/hiddify-core" "$target/bin/hiddify-core"
install -D -m 644 "$scratch/LICENSE.md" "$target/share/licenses/hiddify-core/LICENSE.md"
