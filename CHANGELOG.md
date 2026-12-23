# Changelog

All notable changes are recorded here.  ANOS follows semantic versioning
for its public preview releases.

## [Unreleased]

- v91: removed the diagnostic lab SSH from the image (keys, sshd config,
  unit and test-only SSH address in setup). Normal OTA build; published on
  the `anos-updates` channel.

## [0.1.0-alpha.3] — 2026-12-21 — pre-release

First real-hardware milestone. Validated on an Acer Aspire S5 (Intel IMSM
RAID0, Windows dual boot): UEFI installation from the English wizard, a
dedicated ANOS ESP and a systemd-boot menu with ANOS/Windows Boot Manager;
signed A/B update v88→v89, rollback v90→v89 (no PIN), and v90 confirmed
after PIN — user state (Wi‑Fi, VPN, OpenCode) preserved.  v90 adds the
«Обновление ANOS» block (check/install/reboot) and the GitHub `anos-updates`
channel.

- Installer v73: menu option **D — Disk tools** to shrink an unmounted NTFS
  partition inside ANOS (ntfsresize preflight, parted resize and new ANOS
  partition); includes parted, ntfs-3g and libs in the live root.
- Unit test for shrink arithmetic (`test_installer_disk_tools.py`).
- v74: Intel IMSM RAID0 support — mdadm/mdmon in root and initrd,
  automatic `mdadm --assemble --scan --run` before listing partitions/attaching
  the carrier, mdadm udev rules.
- v75: storage diagnostics (lsblk, mdstat, mdadm verbose/detail-platform,
  dmesg) printed automatically when no partitions are visible.
- v76: full diagnostics are saved as ANOS-DIAG.TXT on the installer FAT ESP
  (screen scrollback is unavailable on S5); consoleblank=0 in the installer
  boot entry.
- v77: after mdadm assembly run partx -a/-u on md devices (active IMSM array
  was not exposing partition children in lsblk); diagnostics-save failure
  reason is shown and the log falls back to the ext4 carrier.
- v78: recursive block-device walk — IMSM md126 partitions are nested under
  sda→md126→md126p4 and were missed by one-level targets()/parent lookups.
- v79: parted resizepart runs on a pseudo-TTY and answers "Yes" to its
  shrink warning (script mode returned UNHANDLED and aborted the resize).
- v80: menu option E prepares a dedicated ANOS ESP (mkfs.vfat, ANOSESP label,
  ESP flag); install prefers it because the 100MB Windows ESP is too small
  for vmlinuz+initrd.  Adds dosfstools (mkfs.vfat).
- v81: initrd runs partx -a/-u and blockdev --rereadpt on md devices after
  mdadm assembly (carrier partition UUID was missing -> dracut emergency).
- v82: initrd gets mdadm udev rules; on missing carrier it prints mdstat,
  /dev/md*, /dev/disk/by-uuid, /proc/partitions to console and waits for a photo.
- v83: wrap the initrd md* rescan loop with `set +f` (set -efu enables
  noglob, so the loop never expanded and partx was not executed).
- v84: USB VPN/OpenCode import via user file picker (any USB label/filename;
  ANOSVPN fixed-label mount removed); systemd-boot menu timeout plus a copied
  Windows Boot Manager entry; duplicate ANOS NVRAM entries are removed.
- v85: use efibootmgr -o and -b XXXX -B (the long --bootorder/--delete
  options do not exist, so BootOrder and de-duplication silently did not apply).
- v86: USB panel lists all files (not only PDF/JPG/MP4); restore lab SSH
  (key-only, old host key) and show Wi-Fi IP in setup for diagnosis.
- v87: make /etc/anos-ssh 0755 (anos-kiosk could not existsSync it at 0700)
  and always compute the SSH IPv4 for display.
- v88: write authorized_keys from the real ~/.ssh path (v87 build had a bogus
  path so root publickey auth was denied).
- v89: update hardening: TLS verification, disk-backed staging, recursive
  vfat ESP lookup, per-generation initrd/vmlinuz on ESP; first real A/B OTA on S5.
- v90: built-in «Обновление ANOS» UI block (check/install/reboot); default
  GitHub update channel config.

## [0.1.0-alpha.2] — 2026-12-18 — pre-release

QEMU-verified A/B update cycle and installer safety fixes.  Not yet verified
on real Acer Aspire S5 hardware / Windows / Secure Boot.

### Added
- QEMU validation of the complete signed A/B cycle: install v70 → arm v71
  → candidate boot → PIN → chat-ready → confirm → automatic removal of the
  superseded slot → arm v72 → confirm again.
- QEMU validation of rollback: unconfirmed candidate (no PIN) is abandoned
  on the next boot and the active generation returns.
- `image/out/anos-installer-v70.img` (5.6 GB raw GPT installer; sha256 in
  `reports/stage-11/installer-image-v70.sha256`).

### Fixed
- Installer refuses ANOS partitions smaller than 10 GiB before formatting.
- Installer sets the ANOS UEFI boot entry first in BootOrder after
  `efibootmgr --create`.
- systemd-boot one-shot entry id must be `anos-candidate.conf` (with `.conf`);
  clearing it is `bootctl set-oneshot ""` (an empty argument, not no argument).
- `firmware-package` finds the ESP with a `blkid` fallback when lsblk has no
  fstype (e.g. init=/bin/sh), and removes the superseded slot after confirm.
- Manifest version numbering for build-v70 is 70 (v67/v68 accidentally kept
  manifest version 64).
- No grub-editenv dependency on systemd-boot installations.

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

## [Unreleased]

- v100: any-version update via full `root.ext4.zst` fallback; v99→v100 bridge
  from VDS source (v100 has no incompatible delta); publish zstd full root;
  clarify settings wording.
- v99: automatic state snapshot before update, post-update app-file guard
  (backup + apply new UI by default), Advanced settings customization toggle
  and restore.
- v98: merge owner state-overlay UI customisations (fullscreen, progress bar,
  text workbench, extended model list) into v96; refresh stale state UI from
  vault-gate after unlock; add English labels.
- v97 (не выпущен, отменён): autoheal stale state-overlay UI.

- v97: one-shot boot unit moves a stale state-overlay copy of the AI Shell UI
  out of the way after vault unlock so the new root generation's UI loads.
- v96: clear Chromium code caches at startup so a persistent vault Electron
  profile cannot keep running the previous generation's renderer.
- v95: system-wide interface language (English by default, Russian selectable,
extensible `apps/ai-shell/locales/*.json`; language stored on the carrier
and available to the PIN gate). English locale added, Russian kept.
- v95: VPN and OpenCode-key import from USB uses an in-app file list instead
of the native dialog, which could return canceled/empty silently.
- v94: update confirmation now uses the local `ui-ready` signal (chat screen
  actually shown) instead of the network-dependent chat-ready; VPN/OpenCode
  problems no longer block confirmation. The PIN gate is English and shows
  only PIN entry plus vault reset (no network settings or boot log).
- Update UI now polls status every 2 seconds and shows the actually booted
  candidate version while awaiting automatic confirmation; no extra press of
  «Проверить обновления» is needed to see the confirmed vN.
