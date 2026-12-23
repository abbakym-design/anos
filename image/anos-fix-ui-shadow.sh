#!/bin/sh
# After vault unlock the state overlay is mounted over /opt.  A stale copy of
# the AI Shell app files in its upper layer would hide the files from the new
# root generation.  If that copy is pre-i18n (no ui-language in index.html),
# move it aside and restart the kiosk once so it loads the new UI.
set -eu
i=0
while [ "$i" -lt 200 ]; do
    if grep -q 'upperdir=/run/anos-firmware/ANOS/state/layers/opt/upper' /proc/self/mountinfo 2>/dev/null; then
        break
    fi
    i=$((i + 1))
    sleep 0.2
done
upper=/run/anos-firmware/ANOS/state/layers/opt/upper/anos/apps/ai-shell
if [ -d "$upper" ] && [ -f "$upper/index.html" ] && ! grep -q 'ui-language' "$upper/index.html"; then
    backup="/run/anos-firmware/ANOS/ai-shell-stale-$(date +%s)"
    mv "$upper" "$backup"
    logger -t anos-fix-ui-shadow "moved stale UI overlay to $backup" 2>/dev/null || true
    systemctl --no-block restart anos-kiosk.service
fi
exit 0
