#!/usr/bin/env python3
"""Патч initrd (newc cpio): добавить модули i915 и раннюю загрузку.

Использование:
  ANOS_PAYLOAD_SHA256=... ANOS_DATA_BLOCKS=... ANOS_ROOT_HASH=... ANOS_VERITY_SALT=...
  python3 lab/initrd-add-i915.py <src.cpio> <dst.cpio> <modules_dir> <root_modules.dep>

- заменяет etc/anos-verity-root новым дескриптором;
- добавляет в usr/lib/modules/<kver>/kernel/... файлы из <modules_dir>
  (basename -> путь берётся из строк modules.dep);
- дописывает строки зависимостей этих модулей в modules.dep и удаляет
  modules.dep.bin, чтобы kmod читал текстовый индекс;
- добавляет etc/modules-load.d/00-anos-i915.conf со строкой i915;
- создаёт недостающие каталоги (mode 040755).
"""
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
MODCONF = b"i915\n"


def read_entry(f):
    magic = f.read(6)
    if not magic:
        return None
    if magic != b"070701":
        raise SystemExit("not newc cpio: %r" % magic)
    fields = [int(f.read(8), 16) for _ in range(13)]
    ns = fields[11]
    name = f.read(ns)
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
    out.write(b"070701")
    for value in fields:
        out.write(b"%08X" % value)
    out.write(name + b"\x00")
    out.write(b"\x00" * ((-out.tell()) % 4))
    out.write(data)
    out.write(b"\x00" * ((-out.tell()) % 4))


def dir_field(ino):
    return [ino, 0o040755, 0, 0, 2, int(time.time()), 0, 0, 0, 0, 0, 0, 0]


def file_field(ino, size, mode=0o100644):
    return [ino, mode, 0, 0, 1, int(time.time()), size, 0, 0, 0, 0, 0, 0]


def main(src, dst, modules_dir, root_dep):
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

    # разобрать root modules.dep
    dep_lines = {}
    with open(root_dep, "r", encoding="utf-8") as f:
        for line in f:
            if ":" not in line:
                continue
            key = line.split(":", 1)[0].strip()
            dep_lines[key] = line.rstrip("\n")

    # файлы модулей: basename -> путь внутри modules/<kver>/
    add_files = {}
    for name in os.listdir(modules_dir):
        if not name.endswith(".ko.xz"):
            continue
        match = [key for key in dep_lines if key.endswith("/" + name)]
        if len(match) != 1:
            raise SystemExit("module %s: found %r in modules.dep" % (name, match))
        add_files[match[0]] = open(os.path.join(modules_dir, name), "rb").read()

    add_lines = []
    for key in sorted(add_files):
        line = dep_lines[key]
        if (MODROOT + key).encode() not in names:
            add_lines.append(line)
        # guard: dependency entries may already exist in modules.dep text
    dep_name = MODROOT + "modules.dep"
    dep_bin = MODROOT + "modules.dep.bin"

    # недостающие каталоги
    need_dirs = set()
    for key in add_files:
        parts = (MODROOT + key).split("/")[:-1]
        for i in range(1, len(parts) + 1):
            path = "/".join(parts[:i])
            if path not in names:
                need_dirs.add(path)
    for path in ["etc/modules-load.d"]:
        if path not in names:
            need_dirs.add(path)

    next_ino = max_ino + 1
    out_entries = []
    for fields, name, data in entries:
        if name == b"etc/anos-verity-root":
            data = NEW_DESCRIPTOR
            fields[6] = len(data)
            out_entries.append((fields, name, data))
            continue
        if name == dep_bin.encode():
            continue  # kmod перейдёт на текстовый modules.dep
        if name == dep_name.encode():
            text = data.decode("utf-8", "replace")
            existing = text.splitlines()
            for line in add_lines:
                if line not in existing:
                    existing.append(line)
            text = "\n".join(existing) + "\n"
            data = text.encode()
            fields[6] = len(data)
            out_entries.append((fields, name, data))
            continue
        if name == b"TRAILER!!!":
            # вставить новые записи перед трейлером
            for path in sorted(need_dirs, key=lambda p: (p.count("/"), p)):
                out_entries.append((dir_field(next_ino), path.encode(), b""))
                next_ino += 1
            for key, blob in sorted(add_files.items()):
                out_entries.append((
                    file_field(next_ino, len(blob)),
                    (MODROOT + key).encode(), blob))
                next_ino += 1
            out_entries.append((
                file_field(next_ino, len(MODCONF)),
                b"etc/modules-load.d/00-anos-i915.conf", MODCONF))
            next_ino += 1
            out_entries.append((fields, name, data))
            continue
        out_entries.append((fields, name, data))

    with open(dst, "wb") as out:
        for fields, name, data in out_entries:
            write_entry(out, fields, name, data)
        # хвост в 512 байт, как у dracut
        out.write(b"\x00" * 512)
    print("entries: %d -> %d; add modules: %d; add lines: %d"
          % (len(entries), len(out_entries), len(add_files), len(add_lines)))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
