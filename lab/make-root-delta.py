#!/usr/bin/env python3
"""Дельта корня для arm-delta: записи >QI (позиция, длина) + блоки, gzip.

Использование: make_root_delta.py <base_root.ext4> <new_root.ext4> <root.delta.gz>
Размеры файлов должны совпадать. Блок 128 КиБ, последний блок — остаток.
"""
import gzip
import os
import struct
import sys

BLOCK = 128 * 1024


def main(base_path, new_path, out_path):
    header = struct.Struct(">QI")
    if os.path.getsize(base_path) != os.path.getsize(new_path):
        raise SystemExit("размеры корней различаются")
    changed = 0
    total = 0
    with open(base_path, "rb") as base, open(new_path, "rb") as new, \
            gzip.open(out_path, "wb", compresslevel=9) as out:
        while True:
            a = base.read(BLOCK)
            b = new.read(BLOCK)
            if not b:
                break
            if len(b) < BLOCK and base.read():
                raise SystemExit("новый корень длиннее базового")
            if a != b:
                out.write(header.pack(total, len(b)))
                out.write(b)
                changed += 1
            total += len(b)
    print("изменено блоков: %d, всего блоков: %d (%.3f ГиБ)"
          % (changed, total // BLOCK, total / 1024**3))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
