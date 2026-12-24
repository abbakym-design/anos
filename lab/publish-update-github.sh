#!/bin/bash
# Publish built image/out/anos-acer-ab-v<N> as rolling GitHub release anos-updates.
set -euo pipefail
cd "$(dirname "$0")/.."
VER="${1:?usage: publish-update-github.sh VERSION [PACKAGE_DIR]}"
PKG="${2:-image/out/anos-acer-ab-v$VER}"
CHANNEL="${ANOS_CHANNEL:-canary}"
case "$CHANNEL" in canary) TAG=anos-updates-canary;; stable) TAG=anos-updates;; *) echo "bad channel: $CHANNEL"; exit 1;; esac
python3 lab/update_gate.py "$VER" --channel "$CHANNEL"
TOK=$(cat .secrets/github-token)
REPO=abbakym-design/anos
API="https://api.github.com/repos/$REPO"
# Compressed complete root is the fallback for a device that skipped releases.
if [ ! -f "$PKG/root.ext4.zst" ]; then
  zstd -19 -T0 -q -f -o "$PKG/root.ext4.zst" "$PKG/root.ext4"
fi
assets=(manifest.json manifest.sig vmlinuz initrd.img root.ext4.zst)
[ -f "$PKG/root.delta.gz" ] && assets+=(root.delta.gz)
for f in "${assets[@]}"; do test -f "$PKG/$f"; done
code=$(curl -sS --max-time 30 -o /tmp/gh-rel.json -w '%{http_code}' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' "$API/releases/tags/$TAG")
if [ "$code" = 404 ]; then
  curl -sS --max-time 30 -X POST -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' -H 'Content-Type: application/json' \
    -d "{\"tag_name\":\"$TAG\",\"target_commitish\":\"main\",\"name\":\"ANOS update channel ($CHANNEL)\",\"body\":\"Rolling signed A/B update channel ($CHANNEL). Assets replaced per release; verify manifest.json + manifest.sig.\",\"prerelease\":true}" \
    "$API/releases" -o /tmp/gh-rel.json
else
  test "$code" = 200
fi
RID=$(python3 -c 'import json;print(json.load(open("/tmp/gh-rel.json"))["id"])')
python3 -c 'import json; d=json.load(open("/tmp/gh-rel.json")); print("\n".join(str(a["id"]) for a in d.get("assets",[])))' > /tmp/gh-asset-ids
while read -r id; do [ -n "$id" ] || continue; curl -sS --max-time 30 -o /dev/null -X DELETE -H "Authorization: Bearer $TOK" "$API/releases/assets/$id"; done < /tmp/gh-asset-ids
for f in "${assets[@]}"; do
  out=$(curl -sS --max-time 1800 --retry 3 --retry-delay 5 -o /tmp/gh-asset.json -w '%{http_code}' -X POST -H "Authorization: Bearer $TOK" \
    -H 'Content-Type: application/octet-stream' --data-binary "@$PKG/$f" \
    "https://uploads.github.com/repos/$REPO/releases/$RID/assets?name=$f")
  echo "$f -> $out"
  test "$out" = 201
done
for i in 1 2 3 4 5 6; do
  code=$(curl -sS -L --max-time 60 -o /tmp/gh-man-served -w '%{http_code}' "https://github.com/$REPO/releases/download/$TAG/manifest.json")
  echo "url try $i: $code"
  [ "$code" = 200 ] && break
  sleep 10
done
cmp -s /tmp/gh-man-served "$PKG/manifest.json"
echo "Published update channel $TAG: $PKG"
if [ "$CHANNEL" = stable ]; then
  # Every stable also ships a bootable Quick-install USB image.  Building needs
  # Linux loop/UEFI tools; skip cleanly on a non-Linux host.
  if [ -f /usr/lib/systemd/boot/efi/systemd-bootx64.efi ] && { command -v sgdisk >/dev/null 2>&1 || [ -x /usr/sbin/sgdisk ]; }; then
    bash lab/publish-installer-github.sh "$VER" "$PKG" || echo "WARN: installer publish failed"
  else
    echo "Installer publish skipped: Linux UEFI tools are not installed on this host."
  fi
fi
