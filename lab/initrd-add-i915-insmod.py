#!/usr/bin/env python3
"""Безопасный патч initrd: ранняя загрузка i915 через insmod (без modprobe).

Использование:
  ANOS_PAYLOAD_SHA256=... ANOS_DATA_BLOCKS=... ANOS_ROOT_HASH=... ANOS_VERITY_SALT=...
  python3 lab/initrd-add-i915-insmod.py <src.cpio> <dst.cpio> <modules_xz_dir>

Что делает:
- заменяет etc/anos-verity-root новым дескриптором;
- добавляет распакованные .ko модули i915-цепочки (ядро 6.12.121+deb13-amd64);
- НЕ трогает modules.dep.bin (modprobe продолжает работать для root/dm-verity);
- добавляет unit etc/systemd/system/anos-early-i915.service + symlink в
  etc/systemd/system/sysinit.target.wants/; unit выполняет insmod по порядку
  (ошибки уже загруженных модулей игнорируются).
"""
import lzma
import os
import sys
import time

NEW_DESCRIPTOR = (
    os.environ["ANOS_PAYLOAD_SHA256"].encode() + b" "
    + os.environ.get("ANOS_DATA_BLOCKS", "738878").encode() + b" "
    + os.environ["ANOS_ROOT_HASH"].encode() + b" "
    + os.environ["ANOS_VERITY_SALT"].encode() + b"\n"
)
KVER = "6.12.121+deb13-amd64"
MODROOT = "usr/lib/modules/%s/" % KVER

ORDER = [
    "kernel/drivers/gpu/drm/drm",
    "kernel/drivers/gpu/drm/drm_buddy",
    "kernel/drivers/gpu/drm/drm_kms_helper",
    "kernel/drivers/media/rc/rc-core",
    "kernel/drivers/media/cec/core/cec",
    "kernel/drivers/acpi/video",
    "kernel/drivers/platform/x86/wmi",
    "kernel/drivers/i2c/algos/i2c-algo-bit",
    "kernel/drivers/gpu/drm/ttm/ttm",
    "kernel/drivers/gpu/drm/display/drm_display_helper",
    "kernel/drivers/gpu/drm/i915/i915",
]


def unit_text():
    cmds = "; ".join(
        "/sbin/insmod /%s%s.ko 2>/dev/null || true" % (MODROOT, rel) for rel in ORDER)
    return (
        "[Unit]\n"
        "Description=ANOS early i915 in initrd\n"
        "DefaultDependencies=no\n"
        "After=systemd-modules-load.service\n"
        "\n[Service]\n"
        "Type=oneshot\n"
        "RemainAfterExit=yes\n"
        "ExecStart=/bin/sh -c '%s'\n"
        "\n[Install]\n"
        "WantedBy=sysinit.target\n" % cmds
    ).encode()


def read_entry(f):
    magic = f.read(6)
    if not magic:
        return None
    if magic != b"070701":
        raise SystemExit("not newc cpio")
    fields = [int(f.read(8), 16) for _ in range(13)]
    namesize = fields[11]
    name = f.read(namesize)
    if name.endswith(b"\x00"):
        name = name[:-1]
    pos = f.tell()
    f.seek((-pos) % 4, 1)
    size = fields[6]
    data = f.read(size) if size else b""
    pos = f.tell()
    f.seek((-pos) % 4, 1)
    return fields, name, data


def write_entry(out, fields, name, data):
    fields = list(fields)
    fields[11] = len(name) + 1
    out.write(b"070701")
    for value in fields:
        out.write(b"%08X" % value)
    out.write(name + b"\x00")
    out.write(b"\x00" * ((-out.tell()) % 4))
    out.write(data)
    out.write(b"\x00" * ((-out.tell()) % 4))


def main(src, dst, moddir):
    entries = []
    with open(src, "rb") as f:
        while True:
            entry = read_entry(f)
            if entry is None:
                break
            entries.append(entry)
            if entry[1] == b"TRAILER!!!":
                break
    names = {name for _, name, _ in entries}
    max_ino = max(fields[0] for fields, _, _ in entries)
    next_ino = max_ino + 1

    add_files = {}
    for rel in ORDER:
        base = os.path.basename(rel)
        path = os.path.join(moddir, base + ".ko.xz")
        blob = lzma.decompress(open(path, "rb").read())
        add_files[rel + ".ko"] = blob

    unit = unit_text()
    symlink_name = "etc/systemd/system/sysinit.target.wants/anos-early-i915.service"
    symlink_target = b"../anos-early-i915.service"

    need_dirs = set()
    for path in list(add_files) + [symlink_name, "etc/systemd/system/anos-early-i915.service"]:
        parts = path.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            p = "/".join(parts[:i])
            if p not in names:
                need_dirs.add(p)

    out_entries = []
    for fields, name, data in entries:
        if name == b"etc/anos-verity-root":
            data = NEW_DESCRIPTOR
            fields[6] = len(data)
            out_entries.append((fields, name, data))
            continue
        if name == b"TRAILER!!!":
            for path in sorted(need_dirs, key=lambda p: (p.count("/"), p)):
                out_entries.append((
                    [next_ino, 0o040755, 0, 0, 2, int(time.time()), 0, 0, 0, 0, 0, 0, 0],
                    path.encode(), b""))
                next_ino += 1
            for path, blob in sorted(add_files.items()):
                out_entries.append((
                    [next_ino, 0o100644, 0, 0, 1, int(time.time()), len(blob),
                     0, 0, 0, 0, 0, 0],
                    (MODROOT + path).encode(), blob))
                next_ino += 1
            out_entries.append((
                [next_ino, 0o100644, 0, 0, 1, int(time.time()), len(unit),
                 0, 0, 0, 0, 0, 0],
                b"etc/systemd/system/anos-early-i915.service", unit))
            next_ino += 1
            out_entries.append((
                [next_ino, 0o120777, 0, 0, 1, int(time.time()), len(symlink_target),
                 0, 0, 0, 0, 0, 0],
                symlink_name.encode(), symlink_target))
            next_ino += 1
            out_entries.append((fields, name, data))
            continue
        out_entries.append((fields, name, data))

    with open(dst, "wb") as out:
        for fields, name, data in out_entries:
            write_entry(out, fields, name, data)
        out.write(b"\x00" * 512)
    print("entries: %d -> %d; modules: %d" % (len(entries), len(out_entries), len(add_files)))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3])
