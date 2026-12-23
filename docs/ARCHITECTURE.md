# Architecture

This document describes the ANOS prototype as it exists in the stage-11
tree.  It is intentionally short; the detailed design notes are under
`reports/`.

## Boot chain

1. UEFI firmware starts `EFI/BOOT/BOOTX64.EFI` from the ESP.  This is
   `systemd-boot`, installed from the systemd EFI binary.
2. `loader/entries/an-installer.conf` (or the installed ANOS entry) points at
   `/ANOS/vmlinuz` and `/ANOS/initrd.img` on the ESP and supplies the kernel
   command line: the ANOS generation, carrier UUID and root SHA-256.
3. The initrd finds the ANOS carrier, verifies the signed manifest, verifies
   the root SHA-256 and (where present) attaches dm-verity, then switches to
   the verified root filesystem.
4. A generation is addressed by the SHA-256 of its signed `manifest.json`.
   A candidate generation is never selected until its manifest signature and
   file hashes have been checked.

The carrier is a partition labelled `ANOS` with this layout:

```
ANOS/
  slots/<generation>/{manifest.json,manifest.sig,vmlinuz,initrd.img,root.ext4[,root.delta.gz]}
  session-vault/vault.luks
  state/...
```

## Session vault and state

`/opt/anos/bin/anos-vault` is a root-owned socket broker
(`anos-vault.socket`).  It creates a LUKS2 vault (argon2id) under
`ANOS/session-vault/vault.luks` from a PIN of 10–32 digits, opens and closes
the session, and applies the state layer after a successful unlock.
The session filesystem is mounted at `/run/anos-vault/session`; the AI Shell
uses its `data/` directory (for example `provider.json`) and the unlocked
state is exposed from the carrier.

The installer creates the same vault with the PIN entered in the wizard and
stores the optional OpenCode key in `data/provider.json` (mode 0600, owned by
the kiosk account).

If the vault cannot be unlocked, `anos-kiosk.service` does not start and the
PIN gate (`apps/ai-shell/vault-gate.cjs`) is the only UI.

## AI Shell

`ai-shell` is an Electron application shown through `cage` on Wayland.  It
contains the chat UI, canvas, workbench (documents/PDF), web-tab tools and
voice input.  The agent is a local OpenCode server started by the shell;
models can be a free tier or a user-provided OpenCode key.  The shell UI is localized (English by default, Russian selectable via the
Interface language setting in the setup screen; see docs/LOCALIZATION.md);
chat replies and voice input accept Russian and English.  Boot messages and
the installer wizard are English.

## Updating the base image

`/opt/anos/bin/anos-update` implements `status`, `check`, `install` and
`cancel`.  Configuration lives in `/etc/anos/update.json` (`url`, optional
`user`/`password`).  The checker downloads `manifest.json` and its Ed25519
signature (`manifest.sig`), compares the version with the active generation
and writes `/run/anos-update-status.json`.  `install` downloads the kernel,
initrd and root delta (or full root) and arms a signed A/B candidate via
`firmware-package arm-delta`.  The operator can confirm or roll back after a
reboot; the state layer and vault survive the switch.

The periodic check is driven by `anos-update-check.timer`; the vault broker
also performs a quiet check after the state layer is applied.

See [docs/UPDATES.md](UPDATES.md) for operator commands.

## Installer

`image/anos-installer.py` runs as a text wizard on tty1 when the kernel
command line contains `anos.installer=1`.  It:

1. lists candidate partitions and never offers any partition of the live
   installer disk;
2. requires a typed `YES` confirmation before `mkfs.ext4` on the selected
   partition (other partitions are untouched);
3. reads a PIN twice (10–32 digits) and an optional OpenCode key;
4. copies the current signed slot, creates the vault and writes
   `provider.json` when a key was supplied;
5. finds the ESP on the target disk, writes systemd-boot, `/ANOS/vmlinuz`,
   `/ANOS/initrd.img` and the loader entry pointing to the carrier UUID,
   then asks `efibootmgr` to register an `ANOS` NVRAM boot entry (the
   `EFI/BOOT/BOOTX64.EFI` fallback works even without it).

The installer prototype was built and run through QEMU/OVMF; see
`reports/stage-11/uefi-install-test.md` and `reports/stage-11/installer-image.md`.

## Security model (short)

- The root filesystem is read-only and verified before switch-root.
- System changes only reach a signed A/B generation.
- User and service state is encrypted inside the LUKS2 vault and needs the
  PIN after boot or idle lock.
- The installer never touches partitions other than the explicitly selected
  one, but there is no backup or Windows boot-manager integration yet.
- This is a prototype: do not deploy it with untrusted users or valuable
  data until the security review in the reports is complete.
