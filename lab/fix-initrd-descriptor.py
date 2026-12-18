#!/usr/bin/env python3
"""Пересборка initrd с новым дескриптором verity без потери остальных записей.

Читает cpio-архив исходного initrd напрямую, заменяет содержимое etc/anos-verity-root
и пишет новый cpio (newc) без промежуточной распаковки на диск.
"""
import os
import sys

NEW = (
    os.environ["ANOS_PAYLOAD_SHA256"].encode() + b" "
    + os.environ.get("ANOS_DATA_BLOCKS", "738878").encode() + b" "
    + os.environ["ANOS_ROOT_HASH"].encode() + b" "
    + os.environ["ANOS_VERITY_SALT"].encode() + b"\n"
)


def read_entry(f):
    magic = f.read(6)
    if not magic:
        return None
    if magic != b"070701":
        raise SystemExit("not a newc cpio: %r" % magic)
    fields = [int(f.read(8), 16) for _ in range(13)]
    namesize = fields[11]
    name = f.read(namesize)
    if name.endswith(b"\x00"):
        name = name[:-1]
    # выравнивание имени до 4 байт после 110-байтного заголовка
    pos = f.tell()
    pad = (-pos) % 4
    f.seek(pad, 1)
    size = fields[6]
    data = f.read(size) if size else b""
    pos = f.tell()
    f.seek((-pos) % 4, 1)
    return fields, name, data


def write_entry(out, fields, name, data):
    def hdr(n):
        return b"%08X" % n
    out.write(b"070701")
    for value in fields:
        out.write(hdr(value))
    out.write(name + b"\x00")
    pad = (-out.tell()) % 4
    out.write(b"\x00" * pad)
    out.write(data)
    pad = (-out.tell()) % 4
    out.write(b"\x00" * pad)


def main(src, dst):
    replaced = False
    with open(src, "rb") as f, open(dst, "wb") as out:
        while True:
            entry = read_entry(f)
            if entry is None:
                break
            fields, name, data = entry
            if name == b"TRAILER!!!":
                # сохранить размер/поля трейлера как были
                write_entry(out, fields, name, data)
                break
            if name == b"etc/anos-verity-root":
                data = NEW
                fields[6] = len(NEW)
                replaced = True
            write_entry(out, fields, name, data)
        # 512-байтный хвост нулей, как у dracut
        out.write(b"\x00" * 512)
    print("replaced:", replaced)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
