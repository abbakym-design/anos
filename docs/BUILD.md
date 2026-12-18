# Building ANOS

The official build host is Debian 13 (`trixie`) on x86-64, run as root.
The scripts operate on a copy of a previous verified root image and are
kept under `recovery/` as numbered steps (`build-v55.sh` … `build-v70.sh`).

## Prerequisites

- Debian 13 amd64, bash, coreutils, zstd
- e2fsprogs (debugfs, e2fsck, mke2fs), dosfstools for ESP images
- dracut (and the dracut modules used by the initrd build)
- openssl (Ed25519 signing/verification), python3
- Node.js 22.12+ for the AI Shell tests

Build outputs are written to `image/out/` and are intentionally ignored by
git.  Public releases do not commit multi-gigabyte root images.

## Build

From the repository root as root:

```sh
bash recovery/build-v70.sh
```

The script is a record of the current stage-11 build.  It uses absolute
paths from the author's workstation (`/Users/Pavel/KIMI/newmain/ANOS-final`)
— adjust those to your checkout before running.  The lower-level rules and
the A/B manifest procedure are documented in [image/README.md](../image/README.md)
and `reports/stage-8/readiness.md`.

The stage-11 lab installer image is `image/out/anos-installer-v70.img`
(5.6 GB raw GPT: EFI + ANOSCARRIER).  It is built from a previous verified
template by updating the ESP loader entry `/ANOS/vmlinuz`, `/ANOS/initrd.img`
and loader entry, then writing the signed slot carrier.  `reports/stage-11/installer-image.md`
records the layout and the v56–v57 bring-up; `reports/stage-11/v70-cycle-qemu.md`
records the v70/v71/v72 QEMU update-and-confirm cycle.

The signed release key is intentionally not in this repository.  Supply a
fresh public key via the build's documented variables when building your
own image; do not reuse the author's private keys.

## Tests

```sh
node --test tests/scenarios/*.test.cjs
python3 -m compileall -q image services tests
```

The Node scenario suite runs on CI (`.github/workflows/ci.yml`).  Some
Python tests require Linux tools (cryptsetup, e2fsprogs) and are run on a
build/lab host rather than on GitHub-hosted runners.

Firmware slot state-machine tests (signing, delta and confirm/cancel) run on
CI too:

```sh
python3 tests/scenarios/test_firmware_delta.py
python3 tests/scenarios/test_firmware_confirm.py
```

## Lab VM

`lab/vm/` contains QEMU helpers and notes.  The UEFI path used during stage
11 was verified with OVMF from the UTM distribution
(`-bios` with a combined edk2 image).  See `lab/vm/README.md`.
