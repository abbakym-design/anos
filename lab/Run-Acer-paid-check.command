#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
identity=$(image/out/Connect-to-Acer.command 'hostname; id -u' < /dev/null)
[[ "$identity" == $'anos-acer\n0' ]] || exit 1
scratch=$(mktemp -d "${TMPDIR:-/tmp}/anos-load-tools.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
COPYFILE_DISABLE=1 tar -czf "$scratch/tools.tar.gz" -C lab video-agent-load.cjs acer-load-runner.py
image/out/Connect-to-Acer.command 'install -d -o anos-kiosk -g anos-kiosk -m 700 /run/anos-stage0-load; tar -xzf - -C /run/anos-stage0-load; chmod 644 /run/anos-stage0-load/video-agent-load.cjs /run/anos-stage0-load/acer-load-runner.py' < "$scratch/tools.tar.gz"
rm -rf -- "$scratch"
trap - EXIT
exec image/out/Connect-to-Acer.command 'python3 /run/anos-stage0-load/acer-load-runner.py'
