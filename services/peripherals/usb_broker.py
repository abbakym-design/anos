"""Publish approved files from read-only removable data partitions."""

import json
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile
import time
import uuid

DRIVERS = {"vfat": "vfat", "exfat": "exfat", "ntfs": "ntfs3", "ntfs3": "ntfs3"}
FORMATS = {".jpg", ".jpeg", ".pdf", ".mp4"}
MAX_SIZE = 16 * 1024 * 1024
MOUNT_OPTIONS = {"ro", "nosuid", "nodev", "noexec"}
ROOT = Path("/run/anos-usb")
ANOSVPN_MOUNT = Path("/run/anos/import")


def read_devices(rows, transport=None):
    for row in rows:
        mode = row.get("tran") or transport
        if mode == "usb" and row.get("type") in {"disk", "part"}:
            yield row
        yield from read_devices(row.get("children", []), mode)


def anosvpn_volume(row):
    return (row.get("type") == "part"
            and re.fullmatch(r"/dev/sd[a-z]+[0-9]+", row.get("name", "")) is not None
            and row.get("fstype") == "vfat"
            and (row.get("label") or "").upper() == "ANOSVPN"
            and str(ANOSVPN_MOUNT) in (row.get("mountpoints") or [])
            and checked_mount(str(ANOSVPN_MOUNT)))


def safe_volume(row):
    name = row.get("name", "")
    if re.fullmatch(r"/dev/sd[a-z]+[0-9]*", name) is None:
        return False
    if (row.get("label") or "").upper() == "ANOSVPN":
        return anosvpn_volume(row)
    return row.get("fstype") in DRIVERS


def checked_mount(point):
    try:
        options = sp.check_output(["findmnt", "-n", "-o", "OPTIONS", "-M", point], text=True,
                                  stderr=sp.DEVNULL).strip().split(",")
    except sp.CalledProcessError:
        return False
    return MOUNT_OPTIONS.issubset(options)


def inventory(point, label, volume_id, allowed_formats=FORMATS, mountpoint=None,
              count_only_allowed=False):
    if not checked_mount(mountpoint or point):
        return None
    files = []
    count = 0
    with os.scandir(point) as directory:
        for index, row in enumerate(directory):
            if index >= 1024:
                break
            if (not row.name.startswith(".") and row.is_file(follow_symlinks=False)
                    and all(ch.isprintable() for ch in row.name)):
                if not count_only_allowed:
                    count += 1
                suffix = Path(row.name).suffix.lower()
                if suffix not in allowed_formats or len(files) >= 80:
                    continue
                size = row.stat(follow_symlinks=False).st_size
                if 0 < size <= MAX_SIZE:
                    if count_only_allowed:
                        count += 1
                    files.append({"name": row.name, "size": size})
    files.sort(key=lambda row: row["name"].casefold())
    return {"id": volume_id, "label": label, "total": count, "files": files}


def write_state(volumes, root=ROOT):
    data = json.dumps({"volumes": volumes}, ensure_ascii=False)
    with tempfile.NamedTemporaryFile(dir=root, delete=False, mode="w") as file:
        file.write(data)
        os.fchmod(file.fileno(), 0o644)
    os.replace(file.name, root / "inventory.json")


def run():
    assert os.geteuid() == 0
    import pwd
    user = pwd.getpwnam("anos-kiosk")
    ROOT.mkdir(mode=0o755, exist_ok=True)
    if ROOT.resolve() != ROOT or ROOT.stat().st_uid != 0:
        raise SystemExit("Unsafe media root")
    active = {}
    while True:
        rows = json.loads(sp.check_output(["lsblk", "--json", "--paths", "--output",
            "NAME,TYPE,TRAN,FSTYPE,LABEL,MOUNTPOINTS,MAJ:MIN"], text=True))["blockdevices"]
        present = {(row["name"], row.get("maj:min")): row for row in read_devices(rows) if safe_volume(row)}
        for key in list(active):
            if key not in present:
                point, _, owned_mount = active.pop(key)
                if owned_mount:
                    sp.run(["umount", "-l", point], stdout=sp.DEVNULL, stderr=sp.DEVNULL)
                try:
                    if point.is_symlink():
                        point.unlink()
                    else:
                        point.rmdir()
                except OSError:
                    pass
        for key, row in present.items():
            if key in active or len(active) >= 6:
                continue
            if (row.get("label") or "").upper() == "ANOSVPN":
                if not anosvpn_volume(row):
                    continue
                volume_id = uuid.uuid4().hex
                point = ROOT / ("vol-" + volume_id)
                point.symlink_to(ANOSVPN_MOUNT, target_is_directory=True)
                active[key] = (point, volume_id, False)
                continue
            mounted = [Path(point) for point in (row.get("mountpoints") or []) if point]
            for point in mounted:
                if point.parent == ROOT and re.fullmatch(r"vol-[a-f0-9]{32}", point.name) and checked_mount(point):
                    active[key] = (point, point.name[4:], True)
                    break
            if mounted:
                continue
            volume_id = uuid.uuid4().hex
            point = ROOT / ("vol-" + volume_id)
            point.mkdir(mode=0o700)
            flags = f"ro,nosuid,nodev,noexec,uid={user.pw_uid},gid={user.pw_gid},dmask=0077,fmask=0177"
            process = sp.run(["mount", "-t", DRIVERS[row["fstype"]], "-o", flags, row["name"], point],
                             stdout=sp.DEVNULL, stderr=sp.DEVNULL)
            if process.returncode:
                point.rmdir()
                continue
            active[key] = (point, volume_id, True)
        volumes = []
        for key, (point, volume_id, owned_mount) in active.items():
            label = present[key].get("label") or "USB"
            try:
                if label.upper() == "ANOSVPN":
                    row = present[key]
                    if (not anosvpn_volume(row) or not point.is_symlink()
                            or point.resolve(strict=True) != ANOSVPN_MOUNT):
                        continue
                    view = inventory(point, label, volume_id, allowed_formats={".pdf"},
                                     mountpoint=ANOSVPN_MOUNT, count_only_allowed=True)
                else:
                    view = inventory(point, label, volume_id)
            except OSError:
                continue
            if view is not None:
                volumes.append(view)
        write_state(volumes)
        time.sleep(2)


if __name__ == "__main__":
    run()
