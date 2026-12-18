#!/usr/bin/env python3
"""Генерация dm-verity дерева (формат 1, no-superblock), побайтно как veritysetup format.

Использование: verity_tree.py <image> <tree_out> <salt_hex>
Печатает: data_blocks=<n> root_hash=<hex>
Порядок уровней в файле: от верхнего к нижнему (reversed), корневой уровень
(одиночный хеш) в файл не пишется.
"""
import hashlib
import sys

BS = 4096
HASHES_PER_BLOCK = BS // 32  # 128


def main(image, tree_path, salt_hex):
    salt = bytes.fromhex(salt_hex)
    with open(image, 'rb') as f:
        level0 = []
        while True:
            block = f.read(BS)
            if not block:
                break
            level0.append(hashlib.sha256(salt + block).digest())
    data_blocks = len(level0)
    levels = [level0]
    # Уровни растут, пока уровень не поместится в один блок (128 хешей):
    # этот уровень и есть top-блок, хранящийся в дереве; root = sha(salt+top).
    while len(levels[-1]) > HASHES_PER_BLOCK:
        cur = levels[-1]
        nxt = []
        for i in range(0, len(cur), HASHES_PER_BLOCK):
            chunk = b''.join(cur[i:i + HASHES_PER_BLOCK])
            chunk = chunk + b'\x00' * (BS - len(chunk))
            nxt.append(hashlib.sha256(salt + chunk).digest())
        levels.append(nxt)
    # top-блок = уровень levels[-1] (<= 128 хешей), упакованный с паддингом;
    # root_hash = sha256(salt + top-блок) — сверен с боевым дескриптором v9.
    top = b''.join(levels[-1])
    top = top + b'\x00' * (BS - len(top))
    root = hashlib.sha256(salt + top).digest()
    # Формат veritysetup (сверен с боевым дескриптором v9): дерево = все
    # уровни сверху вниз [top, L1, ..., L0]; каждый уровень — блоки по 128
    # хешей с паддингом нулями до 4096; root = sha256(salt + top-блок).
    with open(tree_path, 'wb') as out:
        for level in reversed(levels):
            for i in range(0, len(level), HASHES_PER_BLOCK):
                chunk = b''.join(level[i:i + HASHES_PER_BLOCK])
                chunk = chunk + b'\x00' * (BS - len(chunk))
                out.write(chunk)
    print(f"data_blocks={data_blocks} root_hash={root.hex()} salt={salt_hex}")


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
