#!/usr/bin/env python3
"""Use the Acer lab network profile and leave a status report for DSOS."""

import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


CARRIER = Path("/run/anos-firmware")
ACER_DISK = Path("/dev/disk/by-uuid/254066f1-5143-431e-8594-17f5b8fd6edd")
LAB = CARRIER / "ANOS/lab"
PROFILE = "ANOS-Lab.nmconnection"
RUNTIME_PROFILES = Path("/run/NetworkManager/system-connections")
REPORT = LAB / "ab-boot-status.json"
VAULT_ACTIVE = Path("/run/anos-vault/carrier-open")


def generation():
    args = Path("/proc/cmdline").read_text().split()
    slots = [arg.removeprefix("anos.generation=") for arg in args if arg.startswith("anos.generation=")]
    if len(slots) != 1 or not re.fullmatch(r"[a-f0-9]{64}", slots[0]):
        raise ValueError("Invalid slot generation")
    return slots[0]


def check_carrier():
    if (not CARRIER.is_mount() or CARRIER.is_symlink() or LAB.resolve(strict=True) != LAB
            or CARRIER.stat().st_dev != ACER_DISK.stat().st_rdev or not LAB.is_dir()):
        raise ValueError("Expected the Acer lab directory on the slot carrier")


def write_atomic(path, data):
    fd, pending = tempfile.mkstemp(prefix=".anos-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(pending, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        Path(pending).unlink(missing_ok=True)


def install_profile():
    source = LAB / "network" / PROFILE
    if source.parent.resolve(strict=True) != source.parent:
        raise ValueError("Invalid lab network directory")
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as profile:
        info = os.fstat(profile.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 65536):
            raise ValueError("Expected a root-owned Wi-Fi profile with mode 0600")
        data = profile.read(65537)
        if len(data) != info.st_size:
            raise ValueError("Wi-Fi profile changed during import")
    RUNTIME_PROFILES.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_atomic(RUNTIME_PROFILES / PROFILE, data)


def command(*args):
    try:
        result = subprocess.run(args, text=True, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip()


def save_status(slot):
    wifi = [p for p in Path("/sys/class/net").iterdir() if (p / "phy80211").exists()]
    state = {
        "generation": slot,
        "bootId": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "b43Loaded": Path("/sys/module/b43").is_dir(),
        "profileLoaded": (RUNTIME_PROFILES / PROFILE).is_file(),
        "networkManagerActive": command("systemctl", "is-active", "NetworkManager.service") == "active",
        "wifiPresent": bool(wifi),
        "wifiConnected": any(
            command("nmcli", "-g", "GENERAL.STATE", "device", "show", p.name).split()[:1] == ["100"]
            for p in wifi
        ),
        "wifiHasIPv4": any(bool(command("nmcli", "-g", "IP4.ADDRESS", "device", "show", p.name)) for p in wifi),
        "sshActive": command("systemctl", "is-active", "anos-lab-sshd.service") == "active",
        "kioskActive": command("systemctl", "is-active", "anos-kiosk.service") == "active",
    }
    with open("/run/anos-firmware-mount.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            active_stat = VAULT_ACTIVE.lstat()
        except FileNotFoundError:
            vault_active = False
        else:
            if (not stat.S_ISREG(active_stat.st_mode) or active_stat.st_uid != 0
                    or active_stat.st_mode & 0o077):
                raise ValueError("Session vault state marker is invalid")
            vault_active = True
        subprocess.run(["mount", "-o", "remount,rw,nosuid,nodev,noexec", CARRIER], check=True)
        try:
            write_atomic(REPORT, (json.dumps(state, sort_keys=True) + "\n").encode())
        finally:
            if not vault_active:
                subprocess.run(["mount", "-o", "remount,ro,nosuid,nodev,noexec", CARRIER], check=True)


def main():
    if sys.argv[1:] not in (["profile"], ["status"]):
        raise SystemExit("Usage: anos-acer-slot-lab {profile|status}")
    check_carrier()
    slot = generation()
    if sys.argv[1] == "profile":
        install_profile()
    else:
        save_status(slot)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Acer A/B Lab: {error}") from None
