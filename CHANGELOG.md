# Changelog

All notable changes are recorded here.  ANOS follows semantic versioning
for its public preview releases.

## [0.1.0-alpha.1] — 2026-12-18 — pre-release

Stage 11 prototype milestone: the first self-contained installer and
signed update path.

### Added

- UEFI x86-64 installer wizard (English text UI): partition selection,
  typed YES confirmation, PIN (10–32 digits), optional OpenCode key.
- Installer creates a LUKS2 session vault, stores the optional provider key
  inside the vault, copies the signed slot and writes a systemd-boot entry
  to the ESP.
- `anos-update` checker and installer with Ed25519-signed manifest,
  automatic timer check and manual operator command; A/B candidate + rollback.
- An `anos-update-check` integration in the vault state application.
- Cloud state snapshots v5–v9 accepted (chat tabs history and navigation,
  light canvas theme, audio setup, renderer fixes).
- Complete removal of the "Пробная вкладка" / test catalog feature and its
  MCP tools, UI and tests.

### Changed

- Generic kiosk service unit: removed the Acer-specific DRM `by-path`
  variables, so the same image can start on other x86-64 UEFI machines.
- `targets()` in the installer never lists partitions of the live medium.
- Boot messages, the installer wizard and the system locale (C.UTF-8) are
  English; chat replies and voice input work RU/EN. The AI Shell interface
  text is currently Russian.

### Verified in QEMU/OVMF

- Installed a GPT target, booted via systemd-boot → PIN gate → PIN →
  AI Shell first-run screen.
- Booted the self-built installer image in OVMF and completed an install
  through its English wizard.
- The v58 installer registers an `ANOS` UEFI boot entry via `efibootmgr`
  (reported success in OVMF); the `EFI/BOOT/BOOTX64.EFI` fallback also works.
- v59 sets the system locale to `C.UTF-8` (English) and was installed via the
  OVMF wizard to completion.
- v60 adds a systemd-boot A/B bridge: a candidate entry is armed as a
  one-shot and promoted on confirmation (fixes the gap between the GRUB
  boot.cfg and the UEFI installer).
- v64 requires at least 10 GiB for an ANOS partition (two slots + 2 GiB
  vault), sets ANOS first in UEFI BootOrder after efibootmgr, and no
  longer requires grub-editenv on systemd-boot installations.
- Verified in QEMU: candidate boot → PIN → chat-ready → confirm promotes the
  new generation; an unconfirmed candidate is abandoned on the next boot
  (one-shot rollback).

### Not yet verified / known gaps

- Real Acer Aspire S5 hardware, Windows partition preservation and Secure Boot.
- Roll-out of the update mechanism and the catalog removal to the
  production Acer device.
- System English defaults outside the installer and chat UI.
