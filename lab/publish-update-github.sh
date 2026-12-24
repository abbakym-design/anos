#!/bin/bash
# Publish a built ANOS package:
#   1. immutable versioned release anos-update-v<N> (verified complete set)
#   2. legacy rolling release assets (compat for old clients)
#   3. channel.json pointer in the rolling release, switched LAST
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
IMMTAG="anos-update-v$VER"

# Compressed complete root is the fallback for a device that skipped releases.
if [ ! -f "$PKG/root.ext4.zst" ]; then
  zstd -19 -T0 -q -f -o "$PKG/root.ext4.zst" "$PKG/root.ext4"
fi
assets=(manifest.json manifest.sig vmlinuz initrd.img root.ext4.zst)
[ -f "$PKG/root.delta.gz" ] && assets+=(root.delta.gz)
for f in "${assets[@]}"; do test -f "$PKG/$f"; done
MANIFEST_SHA=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$PKG/manifest.json")

# --- 1. immutable versioned release -----------------------------------------
code=$(curl -sS --max-time 30 -o /tmp/gh-imm.json -w '%{http_code}' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' "$API/releases/tags/$IMMTAG")
if [ "$code" = 404 ]; then
  curl -sS --max-time 30 -X POST -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' -H 'Content-Type: application/json' \
    -d "{\"tag_name\":\"$IMMTAG\",\"target_commitish\":\"main\",\"name\":\"ANOS immutable update v$VER\",\"body\":\"Immutable signed A/B update package v$VER. Referenced by channel.json.\",\"prerelease\":true}" \
    "$API/releases" -o /tmp/gh-imm.json
else
  test "$code" = 200
fi
IMM_RID=$(python3 -c 'import json;print(json.load(open("/tmp/gh-imm.json"))["id"])')
imm_ok=0
if curl -fsSL --max-time 60 "https://github.com/$REPO/releases/download/$IMMTAG/manifest.json" -o /tmp/gh-imm-manifest 2>/dev/null; then
  cmp -s /tmp/gh-imm-manifest "$PKG/manifest.json" && imm_ok=1
fi
if [ "$imm_ok" = 0 ]; then
  python3 -c 'import json; d=json.load(open("/tmp/gh-imm.json")); print("\n".join(str(a["id"]) for a in d.get("assets",[])))' > /tmp/gh-imm-asset-ids
  while read -r id; do [ -n "$id" ] || continue; curl -sS --max-time 30 -o /dev/null -X DELETE -H "Authorization: Bearer $TOK" "$API/releases/assets/$id"; done < /tmp/gh-imm-asset-ids
  for f in "${assets[@]}"; do
    out=$(curl -sS --max-time 1800 --retry 3 --retry-delay 5 -o /tmp/gh-imm-asset.json -w '%{http_code}' -X POST -H "Authorization: Bearer $TOK" \
      -H 'Content-Type: application/octet-stream' --data-binary "@$PKG/$f" \
      "https://uploads.github.com/repos/$REPO/releases/$IMM_RID/assets?name=$f")
    echo "immutable:$f -> $out"
    test "$out" = 201
  done
  for i in 1 2 3 4 5 6; do
    code=$(curl -sS -L --max-time 60 -o /tmp/gh-imm-manifest -w '%{http_code}' "https://github.com/$REPO/releases/download/$IMMTAG/manifest.json")
    echo "immutable url try $i: $code"
    [ "$code" = 200 ] && break
    sleep 10
  done
  cmp -s /tmp/gh-imm-manifest "$PKG/manifest.json"
  echo "Staged immutable release $IMMTAG verified"
else
  echo "Immutable release $IMMTAG already matches manifest"
fi

# --- 2. legacy rolling payload (compat for pre-channel clients) -------------
code=$(curl -sS --max-time 30 -o /tmp/gh-rel.json -w '%{http_code}' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' "$API/releases/tags/$TAG")
if [ "$code" = 404 ]; then
  curl -sS --max-time 30 -X POST -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.github+json' -H 'Content-Type: application/json' \
    -d "{\"tag_name\":\"$TAG\",\"target_commitish\":\"main\",\"name\":\"ANOS update channel ($CHANNEL)\",\"body\":\"Rolling signed A/B update channel ($CHANNEL). The new client follows channel.json to an immutable release; manifest.json remains for older clients.\",\"prerelease\":true}" \
    "$API/releases" -o /tmp/gh-rel.json
else
  test "$code" = 200
fi
RID=$(python3 -c 'import json;print(json.load(open("/tmp/gh-rel.json"))["id"])')
python3 -c 'import json; d=json.load(open("/tmp/gh-rel.json")); print("\n".join("%s\t%s"%(a["id"],a["name"]) for a in d.get("assets",[])))' > /tmp/gh-rel-assets
while IFS=$'\t' read -r id name; do
  [ -n "$id" ] || continue
  [ "$name" = channel.json ] && continue
  curl -sS --max-time 30 -o /dev/null -X DELETE -H "Authorization: Bearer $TOK" "$API/releases/assets/$id"
done < /tmp/gh-rel-assets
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

# --- 3. switch channel pointer LAST ----------------------------------------
python3 - "$VER" "$IMMTAG" "$MANIFEST_SHA" "$REPO" <<'PY' > "$PKG/channel.json"
import json, sys
ver, tag, sha, repo = sys.argv[1:]
print(json.dumps({"format": 1, "version": int(ver),
                  "base": "https://github.com/%s/releases/download/%s" % (repo, tag),
                  "manifest_sha256": sha}))
PY
CHANNEL_IDS=$(python3 -c 'import json; d=json.load(open("/tmp/gh-rel.json")); print("\n".join(str(a["id"]) for a in d.get("assets",[]) if a.get("name")=="channel.json"))')
for id in $CHANNEL_IDS; do [ -n "$id" ] && curl -sS --max-time 30 -o /dev/null -X DELETE -H "Authorization: Bearer $TOK" "$API/releases/assets/$id"; done
out=$(curl -sS --max-time 300 --retry 3 --retry-delay 5 -o /tmp/gh-channel-asset.json -w '%{http_code}' -X POST -H "Authorization: Bearer $TOK" \
  -H 'Content-Type: application/octet-stream' --data-binary "@$PKG/channel.json" \
  "https://uploads.github.com/repos/$REPO/releases/$RID/assets?name=channel.json")
echo "channel.json -> $out"
test "$out" = 201
curl -fsSL --max-time 60 "https://github.com/$REPO/releases/download/$TAG/channel.json" -o /tmp/gh-channel-served
cmp -s /tmp/gh-channel-served "$PKG/channel.json"
echo "Switched $TAG -> $IMMTAG (manifest $MANIFEST_SHA)"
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
