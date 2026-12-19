#!/usr/bin/env python3
"""Add mdadm/mdmon + patched anos-attach-slot to an existing newc initrd.

Keeps every other entry byte-for-byte; new entries are appended before TRAILER.
Usage: patch-initrd-mdadm.py SRC_CPIO DST_CPIO
"""
import os
import sys

MDADM = os.environ.get("ANOS_MDADM", "/tmp/mdadm-files/usr/sbin/mdadm")
MDMON = os.environ.get("ANOS_MDMON", "/tmp/mdadm-files/usr/sbin/mdmon")
ATTACH = os.environ.get("ANOS_ATTACH", "image/dracut/91anos-slots/attach-root.sh")


def read_entry(f):
    magic = f.read(6)
    if not magic:
        return None
    if magic != b"070701":
        raise SystemExit("not a newc cpio: %r" % magic)
    fields = [int(f.read(8), 16) for _ in range(13)]
    name = f.read(fields[11])
    if name.endswith(b"\x00"):
        name = name[:-1]
    f.seek((-f.tell()) % 4, 1)
    data = f.read(fields[6]) if fields[6] else b""
    f.seek((-f.tell()) % 4, 1)
    return fields, name, data


def write_entry(out, fields, name, data):
    out.write(b"070701")
    for value in fields:
        out.write(b"%08X" % value)
    out.write(name + b"\x00")
    out.write(b"\x00" * ((-out.tell()) % 4))
    out.write(data)
    out.write(b"\x00" * ((-out.tell()) % 4))


def new_fields(mode, size, ino):
    return [ino, mode, 0, 0, 1, 0, size, 0, 0, 0, 0, 15, 0]


def main(src, dst):
    partx = os.environ.get("ANOS_PARTX", "/tmp/partx-v80")
    add = {
        b"usr/sbin/mdadm": (open(MDADM, "rb").read(), 0o100755),
        b"usr/sbin/mdmon": (open(MDMON, "rb").read(), 0o100755),
        b"usr/libexec/anos-attach-slot": (open(ATTACH, "rb").read(), 0o100755),
    }
    if os.path.exists(partx):
        add[b"usr/bin/partx"] = (open(partx, "rb").read(), 0o100755)
    for rule in ("01-md-raid-creating.rules", "63-md-raid-arrays.rules",
                 "64-md-raid-assembly.rules", "69-md-clustered-confirm-device.rules"):
        rp = "/tmp/mdadm-files/usr/lib/udev/rules.d/" + rule
        if os.path.exists(rp):
            add[("usr/lib/udev/rules.d/" + rule).encode()] = (open(rp, "rb").read(), 0o100644)
    seen = set()
    with open(src, "rb") as f, open(dst, "wb") as out:
        while True:
            entry = read_entry(f)
            if entry is None:
                raise SystemExit("no TRAILER in cpio")
            fields, name, data = entry
            if name == b"TRAILER!!!":
                for newname, (newdata, mode) in add.items():
                    if newname in seen:
                        continue
                    pf = new_fields(mode, len(newdata), 900000 + len(seen))
                    pf[11] = len(newname) + 1
                    write_entry(out, pf, newname, newdata)
                    seen.add(newname)
                write_entry(out, fields, name, data)
                break
            if name in add:
                data, _mode = add[name]
                fields[6] = len(data)
                seen.add(name)
            write_entry(out, fields, name, data)
        out.write(b"\x00" * 512)
    print("initrd-mdadm: entries", sorted(x.decode() for x in seen))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
