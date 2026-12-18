#!/bin/sh
set -eu

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ] || [ "$(uname -s):$(uname -m)" != Linux:x86_64 ]; then
    echo 'Usage on Debian amd64: sh image/build-kiosk.sh OPENCODE_BINARY [HIDDIFY_CORE_ARCHIVE]' >&2
    exit 2
fi

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
electron="$root/apps/ai-shell/node_modules/electron/dist"
python="$root/.venv/bin/python"
opencode=$(realpath "$1")
case "${ANOS_ACER_SLOT_LAB:-0}" in
    0) ;;
    1)
        : "${ANOS_FIRMWARE_PUBLIC_KEY:?Acer A/B Lab requires a firmware signing public key}"
        : "${ANOS_B43_FIRMWARE:?Acer A/B Lab requires b43 firmware}"
        : "${ANOS_LAB_SSH_AUTHORIZED_KEY:?Acer A/B Lab requires a lab SSH authorized key}"
        : "${ANOS_LAB_SSH_HOST_KEY:?Acer A/B Lab requires a lab SSH host key}"
        ANOS_DRM_DEVICE=${ANOS_DRM_DEVICE:-/dev/dri/by-path/pci-0000:00:02.0-card}
        ;;
    *) echo 'ANOS_ACER_SLOT_LAB must be 0 or 1' >&2; exit 2 ;;
esac
test -x "$electron/electron"
test -x "$opencode"
test "$("$opencode" --version)" = "opencode v2.2.7"
site=$("$python" -c 'import mcp, site; print(site.getsitepackages()[0])')

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
trap 'exit 1' HUP INT TERM
tree="$scratch/tree"
opt="$tree/opt/anos"
install -d "$opt/apps/ai-shell" "$opt/agent/opencode" "$opt/services/mcp/browser" "$opt/services/mcp/canvas" \
    "$opt/tests/fixtures" "$opt/bin" "$tree/etc/sysusers.d" \
    "$tree/etc/systemd/system/multi-user.target.wants" "$tree/etc/polkit-1/rules.d"
install -m 644 "$root/image/49-anos-network.rules" "$tree/etc/polkit-1/rules.d/49-anos-network.rules"
install -D -m 644 "$root/image/85-anos-vpn-usb.rules" "$tree/etc/udev/rules.d/85-anos-vpn-usb.rules"
install -D -m 644 "$root/image/run-anos-import.mount" "$tree/etc/systemd/system/run-anos-import.mount"
install -D -m 644 "$root/image/anos-import.conf" "$tree/etc/tmpfiles.d/anos-import.conf"
install -D -m 644 "$root/image/anos-acer-wifi.conf" "$tree/etc/modules-load.d/anos-acer-wifi.conf"
install -D -m 644 "$root/image/anos-keyboard.conf" "$tree/etc/systemd/system/anos-kiosk.service.d/keyboard.conf"
install -D -m 644 "$root/image/anos-zram.conf" "$tree/etc/systemd/zram-generator.conf"
install -D -m 644 "$root/image/anos-user-sessions.service" "$tree/etc/systemd/system/systemd-user-sessions.service"
install -m 755 "$root/image/anos-prefetch-shell.py" "$opt/bin/anos-prefetch-shell"
install -m 755 "$root/image/anos-root-broker.py" "$opt/bin/anos-root-broker.py"
install -D -m 755 "$root/image/anos-root" "$tree/usr/local/bin/anos-root"
install -m 644 "$root/image/anos-root-operator.service" "$tree/etc/systemd/system/anos-root-operator.service"
ln -s ../anos-root-operator.service "$tree/etc/systemd/system/multi-user.target.wants/anos-root-operator.service"
install -m 755 "$root/image/anos-state.py" "$opt/bin/anos-state.py"
install -m 755 "$root/image/anos-cloud-config.py" "$opt/bin/anos-cloud-config.py"
install -m 755 "$root/image/anos-printer.py" "$opt/bin/anos-printer.py"
install -m 644 "$root/image/anos-state.service" "$tree/etc/systemd/system/"
install -m 755 "$root/image/anos-installer.py" "$opt/bin/anos-installer.py"
ln -s /opt/anos/bin/anos-installer.py "$tree/usr/local/bin/anos-installer"
install -m 644 "$root/image/anos-installer.service" "$tree/etc/systemd/system/anos-installer.service"
ln -s ../anos-installer.service "$tree/etc/systemd/system/multi-user.target.wants/anos-installer.service"
install -m 755 "$root/image/anos-update.py" "$opt/bin/anos-update.py"
ln -s /opt/anos/bin/anos-update.py "$tree/usr/local/bin/anos-update"
install -m 644 "$root/image/anos-update-check.service" "$tree/etc/systemd/system/"
install -m 644 "$root/image/anos-update-check.timer" "$tree/etc/systemd/system/"
install -d "$tree/etc/systemd/system/timers.target.wants"
ln -s ../anos-update-check.timer "$tree/etc/systemd/system/timers.target.wants/anos-update-check.timer"
install -m 644 "$root/image/anos-audio.service" "$tree/etc/systemd/system/anos-audio.service"
ln -s ../anos-audio.service "$tree/etc/systemd/system/multi-user.target.wants/anos-audio.service"
ln -s /opt/anos/bin/anos-state.py "$tree/usr/local/bin/anos-state"
ln -s /opt/anos/bin/anos-cloud-config.py "$tree/usr/local/bin/anos-cloud-config"
ln -s /opt/anos/bin/anos-printer.py "$tree/usr/local/bin/anos-printer"
if [ -n "${ANOS_PREFETCH_PROFILE:-}" ]; then
    install -D -m 644 "$ANOS_PREFETCH_PROFILE" "$opt/share/build/prefetch-pages.json"
fi
install -D -m 644 "$root/image/anos-prefetch-shell.service" "$tree/etc/systemd/system/anos-prefetch-shell.service"
install -d "$tree/etc/systemd/system/sysinit.target.wants"
ln -s ../anos-prefetch-shell.service "$tree/etc/systemd/system/sysinit.target.wants/anos-prefetch-shell.service"

# Overlay only the reviewed i965 package; libva dependencies come from mkosi.
if [ -n "${ANOS_I965_DEB:-}" ]; then
    test "$(dpkg-deb -f "$ANOS_I965_DEB" Package)" = i965-va-driver
    test "$(dpkg-deb -f "$ANOS_I965_DEB" Architecture)" = amd64
    test "$(dpkg-deb -f "$ANOS_I965_DEB" Version)" = 2.4.1+dfsg1-2+anos1
    dpkg-deb -x "$ANOS_I965_DEB" "$tree"
    install -d "$opt/share/build"
    sha256sum "$ANOS_I965_DEB" | cut -d ' ' -f 1 > "$opt/share/build/i965-package.sha256"
fi

# Legacy Broadcom firmware can be supplied from the known working DSOS image.
if [ -n "${ANOS_B43_FIRMWARE:-}" ]; then
    install -d "$tree/usr/lib/firmware/b43"
    install -m 644 "$ANOS_B43_FIRMWARE/"*.fw "$tree/usr/lib/firmware/b43/"
fi

if [ "${ANOS_ACER_SLOT_LAB:-0}" = 1 ]; then
    printf '%s\n' b43 > "$tree/etc/modules-load.d/anos-acer-wifi.conf"
    install -m 755 "$root/image/anos-acer-slot-lab.py" "$opt/bin/anos-acer-slot-lab"
    units="$tree/etc/systemd/system"
    install -d "$units/NetworkManager.service.wants" "$units/timers.target.wants"
    install -m 644 "$root/image/anos-acer-slot-profile.service" \
        "$root/image/anos-acer-slot-status.service" "$root/image/anos-acer-slot-status.timer" "$units/"
    ln -s ../anos-acer-slot-profile.service "$units/NetworkManager.service.wants/anos-acer-slot-profile.service"
    ln -s ../anos-acer-slot-status.timer "$units/timers.target.wants/anos-acer-slot-status.timer"
fi

cp -a "$electron" "$opt/electron"
install -m 755 "$opencode" "$opt/bin/opencode"
voice_root=${ANOS_VOICE_ROOT:-}
if [ -z "$voice_root" ]; then
    voice_archive="$root/image/out/voice/voice-runtime.tar.gz"
    voice_model="$root/image/out/voice/ggml-base.bin"
    if [ ! -s "$voice_archive" ] || [ ! -s "$voice_model" ]; then
        echo 'Voice runtime is required; build it with lab/build-whisper.sh or set ANOS_VOICE_ROOT.' >&2
        exit 1
    fi
    voice_root="$scratch/voice"
    install -d "$voice_root"
    tar -xzf "$voice_archive" -C "$voice_root"
    install -m 644 "$voice_model" "$voice_root/share/ggml-base.bin"
fi
test -x "$voice_root/bin/whisper-server"
test -x "$voice_root/bin/arecord"
test -x "$voice_root/bin/amixer"
test -s "$voice_root/share/ggml-base.bin"
install -d "$opt/voice/bin" "$opt/voice/share"
install -m 755 "$voice_root/bin/whisper-server" "$voice_root/bin/arecord" "$voice_root/bin/amixer" "$opt/voice/bin/"
install -m 644 "$voice_root/share/ggml-base.bin" "$opt/voice/share/"
if [ "$#" -eq 2 ]; then
    sh "$root/image/install-hiddify-core.sh" "$2" "$opt"
fi
cp -a "$site" "$opt/python"
cp "$root/apps/ai-shell/"*.cjs "$root/apps/ai-shell/"*.html "$root/apps/ai-shell/"*.css \
    "$root/apps/ai-shell/"*.js "$root/apps/ai-shell/package.json" "$opt/apps/ai-shell/"
cp -a "$root/apps/ai-shell/gallery" "$opt/apps/ai-shell/"
install -m 644 "$root/lab/fixtures/h264-smoke.mp4" "$opt/apps/ai-shell/h264-smoke.mp4"
cp "$root/agent/opencode/opencode.json" "$opt/agent/opencode/"
install -d "$tree/etc/opencode"
python3 - "$root/agent/opencode/opencode.json" "$tree/etc/opencode/opencode.json" <<'PY'
import json
import sys
from pathlib import Path

source, target = map(Path, sys.argv[1:])
config = json.loads(source.read_text())
target.write_text(json.dumps({"policies": config["policies"]}, indent=2) + "\n")
target.chmod(0o644)
PY
cp "$root/services/mcp/browser/server.py" "$opt/services/mcp/browser/"
cp "$root/services/mcp/canvas/server.py" "$opt/services/mcp/canvas/"
install -d "$opt/services/mcp/workbench" "$opt/services/workbench"
cp "$root/services/mcp/workbench/server.py" "$opt/services/mcp/workbench/"
cp "$root/services/workbench/"*.py "$opt/services/workbench/"
cp -a "$root/services/workbench/demo" "$opt/services/workbench/"
install -d "$opt/services/peripherals"
install -m 644 "$root/services/peripherals/usb_broker.py" "$opt/services/peripherals/"
cat > "$opt/bin/anos-python" <<'EOF'
#!/bin/sh
export PYTHONPATH=/opt/anos/python
exec /usr/bin/python3 "$@"
EOF
chmod 755 "$opt/bin/anos-python"

cat > "$tree/etc/sysusers.d/anos-kiosk.conf" <<'EOF'
u anos-kiosk - "ANOS kiosk" /run/anos-kiosk
EOF

cat > "$tree/etc/systemd/system/anos-kiosk.service" <<'EOF'
[Unit]
Description=ANOS AI Shell
After=systemd-user-sessions.service systemd-logind.service
Conflicts=getty@tty1.service

[Service]
User=anos-kiosk
PAMName=login
TTYPath=/dev/tty1
StandardInput=tty
TTYReset=yes
StandardOutput=journal
RuntimeDirectory=anos-kiosk
RuntimeDirectoryMode=0700
Environment=HOME=/run/anos-kiosk XDG_SESSION_TYPE=wayland TMPDIR=/run/anos-kiosk
Environment=ANOS_OPENCODE=/opt/anos/bin/opencode ANOS_PYTHON=/opt/anos/bin/anos-python
# Cage otherwise extends the kiosk surface across every connected output.
ExecStart=/usr/bin/dbus-run-session -- /usr/bin/cage -m last -- /opt/anos/electron/electron --ozone-platform=wayland /opt/anos/apps/ai-shell
Restart=on-failure
RestartSec=2
EOF

if [ -n "${ANOS_DRM_DEVICE:-}" ]; then
    case "$ANOS_DRM_DEVICE" in
        /dev/dri/by-path/*-card|/dev/dri/card[0-9]) ;;
        *) echo 'ANOS_DRM_DEVICE must name a DRM card device.' >&2; exit 1 ;;
    esac
    # WLR_DRM_DEVICES uses ':' as a separator. PCI by-path names contain ':',
    # so resolve them through a colon-free link in the service runtime directory.
    printf 'ExecStartPre=/usr/bin/ln -sfn -- %s /run/anos-kiosk/drm-card\n' "$ANOS_DRM_DEVICE" >> "$tree/etc/systemd/system/anos-kiosk.service"
    printf '%s\n' "ExecStartPre=/usr/bin/timeout 15 /bin/sh -c 'until test -e /run/anos-kiosk/drm-card; do sleep 0.05; done'" >> "$tree/etc/systemd/system/anos-kiosk.service"
    printf '%s\n' 'Environment=WLR_DRM_DEVICES=/run/anos-kiosk/drm-card' >> "$tree/etc/systemd/system/anos-kiosk.service"
fi

ln -s ../anos-kiosk.service "$tree/etc/systemd/system/multi-user.target.wants/anos-kiosk.service"
# Ранний экран сети (NF-1): статичный сплэш на /dev/fb0 до первого кадра оболочки.
install -m 755 "$root/image/anos-net-splash.py" "$tree/opt/anos/bin/anos-net-splash.py"
install -d "$tree/opt/anos/splash"
if [ -f "$root/image/out/splash-none.bmp" ] && [ -f "$root/image/out/splash-connected.bmp" ]; then
    install -m 644 "$root/image/out/splash-none.bmp" "$root/image/out/splash-connected.bmp" "$tree/opt/anos/splash/"
fi
install -m 644 "$root/image/anos-net-splash.service" "$tree/etc/systemd/system/anos-net-splash.service"
ln -s ../anos-net-splash.service "$tree/etc/systemd/system/multi-user.target.wants/anos-net-splash.service"
install -m 644 "$root/image/anos-usb.service" "$tree/etc/systemd/system/anos-usb.service"
ln -s ../anos-usb.service "$tree/etc/systemd/system/multi-user.target.wants/anos-usb.service"
case "${ANOS_VIDEO_PROFILE:-default}" in
    default) ;;
    vaapi-gl)
        # Tested on Acer HD 3000 with patched i965. Keep other GPU profiles unchanged.
        sed -i 's|--ozone-platform=wayland /opt/anos/apps|--ozone-platform=wayland --enable-features=AcceleratedVideoDecodeLinuxGL /opt/anos/apps|' "$tree/etc/systemd/system/anos-kiosk.service"
        ;;
    *) echo 'Unknown ANOS_VIDEO_PROFILE' >&2; exit 1 ;;
esac
set --
if [ -n "${ANOS_FIRMWARE_PUBLIC_KEY:-}" ]; then
    # Export only the public key into the image, even if supplied a private PEM by mistake.
    install -d "$tree/etc/anos" "$tree/usr/lib/dracut/modules.d/91anos-slots"
    openssl pkey -pubin -in "$ANOS_FIRMWARE_PUBLIC_KEY" -pubout > "$tree/etc/anos/firmware-release.pem"
    install -m 755 "$root/image/firmware-package.py" "$opt/bin/firmware-package"
    install -m 755 "$root/image/dracut/91anos-slots/module-setup.sh" "$tree/usr/lib/dracut/modules.d/91anos-slots/"
    install -m 644 "$root/image/dracut/91anos-slots/attach-root.sh" \
        "$root/image/dracut/91anos-slots/anos-slot-root.service" "$tree/usr/lib/dracut/modules.d/91anos-slots/"
    install -m 644 "$root/image/anos-slot-confirm.path" "$root/image/anos-slot-confirm.service" "$tree/etc/systemd/system/"
    ln -s ../anos-slot-confirm.path "$tree/etc/systemd/system/multi-user.target.wants/anos-slot-confirm.path"
    set -- --package=openssl --package=dmsetup
fi
if [ -n "${ANOS_LAB_SSH_AUTHORIZED_KEY:-}" ] || [ -n "${ANOS_LAB_SSH_HOST_KEY:-}" ]; then
    install -D -m 644 "${ANOS_LAB_SSH_AUTHORIZED_KEY:?}" "$tree/etc/anos-ssh/authorized_keys"
    install -m 600 "${ANOS_LAB_SSH_HOST_KEY:?}" "$tree/etc/anos-ssh/host_ed25519"
    install -m 644 "$root/image/anos-lab-sshd.conf" "$tree/etc/anos-ssh/sshd_config"
    install -m 644 "$root/image/anos-lab-sshd.service" "$tree/etc/systemd/system/anos-lab-sshd.service"
    ln -s ../anos-lab-sshd.service "$tree/etc/systemd/system/multi-user.target.wants/anos-lab-sshd.service"
    ln -s /dev/null "$tree/etc/systemd/system/ssh.service"
    ln -s /dev/null "$tree/etc/systemd/system/ssh.socket"
    printf '%s\n' anos-acer > "$tree/etc/hostname"
    set -- "$@" --package=openssh-server
fi
case "${ANOS_SESSION_VAULT:-0}" in
    0) ;;
    1)
        units="$tree/etc/systemd/system"
        # Keep ownership of the encrypted browser profile across system image updates.
        cat > "$tree/etc/sysusers.d/anos-kiosk.conf" <<'EOF'
g anos-kiosk 61000
u anos-kiosk 61000:anos-kiosk "ANOS kiosk" /run/anos-kiosk
EOF
        install -m 755 "$root/image/anos-vault.py" "$opt/bin/anos-vault"
        install -m 755 "$root/image/anos-vault-kiosk.sh" "$opt/bin/anos-vault-kiosk"
        install -m 644 "$root/image/anos-vault.socket" "$root/image/anos-vault.service" "$root/image/anos-vault-sleep.service" "$units/"
        install -d "$units/sockets.target.wants" "$units/sleep.target.requires" "$units/anos-kiosk.service.d"
        ln -s ../anos-vault.socket "$units/sockets.target.wants/anos-vault.socket"
        ln -s ../anos-vault-sleep.service "$units/sleep.target.requires/anos-vault-sleep.service"
        sed -i 's|-- /opt/anos/electron/electron|-- /opt/anos/bin/anos-vault-kiosk /opt/anos/electron/electron|' "$units/anos-kiosk.service"
        install -m 644 "$root/image/anos-kiosk-vault.conf" "$units/anos-kiosk.service.d/vault.conf"
        install -d "$tree/etc/systemd/sleep.conf.d"
        cat > "$tree/etc/systemd/sleep.conf.d/anos-vault.conf" <<'EOF'
[Sleep]
AllowHibernation=no
AllowHybridSleep=no
AllowSuspendThenHibernate=no
EOF
        set -- "$@" --package=cryptsetup-bin --package=e2fsprogs --package=swayidle
        ;;
    *) echo 'ANOS_SESSION_VAULT must be 0 or 1' >&2; exit 2 ;;
esac
mkosi -C "$root/image" --output=anos-stage0-kiosk --extra-tree="$tree" "$@" build
if [ -n "${ANOS_FIRMWARE_PUBLIC_KEY:-}" ]; then
    sh "$root/image/build-slot-initrd.sh" \
        "$root/image/out/anos-stage0-kiosk.raw" \
        "$root/image/out/anos-stage0-kiosk-slot.initrd"
fi
