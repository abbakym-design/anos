#!/bin/bash
# Publish compressed UEFI installer for the stable package as rolling release anos-installer.
set -euo pipefail
cd "$(dirname "$0")/.."
VER="${1:?usage: publish-installer-github.sh VERSION [PACKAGE_DIR]}"
PKG="${2:-image/out/anos-acer-ab-v$VER}"
IMG="image/out/anos-installer-v$VER.img"
ZST="$IMG.zst"
TAG=anos-installer
TOK=$(cat .secrets/github-token)
REPO=abbakym-design/anos
API="https://api.github.com/repos/$REPO"
if [ ! -f "$IMG" ]; then
  sudo -n python3 lab/build-installer.py --package "$PKG" \
    --public-key lab/vm/installer/acer-ab-lab/release-public.pem --output "$IMG"
fi
if [ ! -f "$ZST" ]; then
  zstd -10 -T0 -q -f -o "$ZST" "$IMG"
fi
python3 - "$ZST" "$IMG" "$VER" <<'PY' > /tmp/anos-installer-sums.txt
import hashlib, pathlib, sys
zst, img, ver = sys.argv[1:]
for name in (zst, img):
    h = hashlib.sha256()
    with open(name, "rb") as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            h.update(chunk)
    print("%s  %s" % (h.hexdigest(), pathlib.Path(name).name))
PY
SUM=/tmp/anos-installer-sums.txt
code=$(curl -sS --max-time 30 -o /tmp/gh-inst-rel.json -w '%{http_code}' \
  -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' \
  "$API/releases/tags/$TAG")
if [ "$code" = 404 ]; then
  curl -sS --max-time 30 -X POST -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' \
    -H 'Content-Type: application/json' \
    -d "{\"tag_name\":\"$TAG\",\"target_commitish\":\"main\",\"name\":\"ANOS installer (latest stable)\",\"body\":\"Bootable UEFI USB installer image for the latest ANOS stable. Download, verify SHA256SUMS.txt, decompress with zstd, write the raw image to USB.\",\"prerelease\":true}" \
    "$API/releases" -o /tmp/gh-inst-rel.json
else
  test "$code" = 200
fi
RID=$(python3 -c 'import json;print(json.load(open("/tmp/gh-inst-rel.json"))["id"])')
python3 -c 'import json; d=json.load(open("/tmp/gh-inst-rel.json")); print("\n".join(str(a["id"]) for a in d.get("assets",[])))' > /tmp/gh-inst-asset-ids
while read -r id; do [ -n "$id" ] || continue; curl -sS --max-time 30 -o /dev/null -X DELETE -H "Authorization: Bearer $TOK" "$API/releases/assets/$id"; done < /tmp/gh-inst-asset-ids
for f in "$ZST" "$SUM"; do
  if [ "$f" = "$SUM" ]; then name=SHA256SUMS.txt; else name=$(basename "$f"); fi
  out=$(curl -sS --max-time 1800 --retry 3 --retry-delay 5 -o /tmp/gh-inst-asset.json -w '%{http_code}' -X POST \
    -H "Authorization: Bearer $TOK" -H 'Content-Type: application/octet-stream' \
    --data-binary "@$f" \
    "https://uploads.github.com/repos/$REPO/releases/$RID/assets?name=$name")
  echo "$name -> $out"
  test "$out" = 201
done
echo "Published installer: $TAG ($IMG)"
