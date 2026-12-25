# ANOS — AI Terminal OS

ANOS is an open-source, appliance-style Linux image that boots into a single
AI workspace.  The prototype is built around an immutable, verified root,
encrypted session state and a small Electron-based `AI Shell`.

> **Pre-release.** ANOS 0.1.0-alpha.3 has been installed, updated and rolled
> back on a real Acer Aspire S5 (Intel IMSM RAID0, Windows dual boot). It is
> still experimental software: back up important data and test on a
> non-critical machine. Current state:
> [reports/stage-11/status.md](reports/stage-11/status.md).
> Latest release: [v0.1.0-alpha.3](https://github.com/abbakym-design/anos/releases/tag/v0.1.0-alpha.3).

### Current state (25.12.2026)

| Component | Current |
|---|---|
| Stable A/B firmware | **v105** (`anos-updates`) |
| Canary channel | v105 |
| Bootable UEFI installer | `anos-installer-v105.img.zst` (936 MB, `anos-installer` release) |
| Source milestone | v0.1.0-alpha.3 |
| Interface language | English by default; Russian selectable. PIN gate is English |
| Confirmed on Acer S5 | v105 (25.12.2026; slot 6d063ee1…) |
| QEMU checks | actual v104 confirm; v105 Advanced free-space QEMU end-to-end; Quick install v101 |
| Evaluation VM image | `anos-vm` release: v105 qcow2 (split parts, PIN 1234567890); docs/VM.md |
| Audit fixes | P0/P1/P2 remediation in `reports/stage-11/audit-2026-12-24-remediation.md` |

## What is in the box

- **AI Shell** (`apps/ai-shell`) — chat, a live canvas, documents/workbench,
  web tabs, voice input and provider settings. Chat and voice input work in
  Russian and English. The interface defaults to English; Russian can be
  chosen in the setup screen and survives updates.
- **Session vault** — a LUKS2 container opened by a 10–32 digit PIN.  The
  unlocked era state lives on an encrypted partition of the ANOS carrier.
  `anos-vault` brokers PIN enrolment, locking and state application.
- **Agent and tools** — a local OpenCode server with canvas, workbench, web
  tab and peripheral tooling (`services/`, `agent/`).
- **Signed A/B system image updates** — `anos-update` checks a signed
  manifest, stages a candidate system image and lets the operator confirm or
  roll back after a reboot.  User state stays in the vault.  From v90 there
  is an «Обновление ANOS» block in the first-run screen; the public channel
  is the GitHub release `anos-updates` (see [docs/UPDATES.md](docs/UPDATES.md)).
- **Evaluation VM image** — a preinstalled QEMU/OVMF qcow2 in the
  rolling GitHub release `anos-vm`, with public PIN `1234567890` and no secrets.
  See [docs/VM.md](docs/VM.md).
- **UEFI installer** — a text wizard for x86-64 UEFI systems. The menu
  explicitly asks `1 = Quick install` (erases the entire selected disk) or
  `2 = Advanced` (a chosen partition). The wizard asks for a PIN and an
  optional OpenCode key, writes systemd-boot to the ESP and creates the
  encrypted vault. A ready image is in the rolling GitHub release
  `anos-installer`.
- **Cloud state** — signed/versioned state snapshots for configuration and
  binaries (reviewed through stage 11).

## Repository layout

| Path | Contents |
| --- | --- |
| `apps/ai-shell/` | Electron renderer, preload, main process and vault gate |
| `services/`, `agent/` | Agent tools, workbench/PDF/WebDAV helpers, prompts |
| `image/` | Image build scripts, installer, updater, vault broker, units |
| `tests/` | Node/Python scenario tests and fixtures |
| `recovery/` | Reproducible image builds (`build-vNN.sh`) |
| `lab/` | QEMU/OVMF harnesses, mocks and lab fixtures |
| `reports/` | Stage-by-stage design notes and evidence |
| `docs/` | Public guides: architecture, build, install, updates |

## Build and test

The image build pipeline targets Debian 13 (trixie) on x86-64 and expects to
run as root.  It needs `dracut`, e2fsprogs, `zstd` and `openssl`; the exact
steps are in [docs/BUILD.md](docs/BUILD.md) and [image/README.md](image/README.md).
Build outputs go to `image/out/` and are not committed.

The test suite runs on Node 22+ and Python 3:

```sh
node --test tests/scenarios/*.test.cjs
python3 -m compileall -q image services tests
```

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — boot chain, vault, AI Shell,
  updates and the carrier layout
- [docs/INSTALL.md](docs/INSTALL.md) — UEFI installer walk-through and warnings
- [docs/UPDATES.md](docs/UPDATES.md) — signed base-image updates and rollback
- [docs/BUILD.md](docs/BUILD.md) — reproducible image build and tests
- [docs/RELEASING.md](docs/RELEASING.md) — versioning, release checklist and rollback
- [SECURITY.md](SECURITY.md) — how to report a vulnerability
- [CONTRIBUTING.md](CONTRIBUTING.md) — issues, pull requests and checks
- [CHANGELOG.md](CHANGELOG.md) — current pre-release notes

## License

Licensed under [Apache-2.0](LICENSE).  Copyright 2026 ANOS contributors.
