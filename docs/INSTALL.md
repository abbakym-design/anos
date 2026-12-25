# Installing ANOS (pre-release)

ANOS currently ships as a UEFI x86-64 installer image built from the
stage-11 tree.  The wizard is a text console and is written in English.
The installed system locale is C.UTF-8 (English). Chat and voice input work
in Russian and English. The AI Shell interface defaults to English; Russian
can be selected in the setup screen (and survives updates).

> **Back up all data first.** Quick install (1) erases the entire chosen disk,
> including Windows and every data partition. It requires at least 11 GiB.
> Check the model, size and path before typing ERASE. For dual boot choose
> Advanced (2). The steps below describe Advanced. Formatting a dedicated
> ESP also erases that partition. Test in a VM first.

## Prepare the installer and the target

1. Build an installer image from the current tree (see
   [docs/BUILD.md](BUILD.md)) or write the release image to a USB drive.
2. Boot the target computer in UEFI mode from that drive.  The image starts
   `systemd-boot`, then the `ANOS Installer (English)` entry.
3. On the target disk leave or create a partition for ANOS of **at least
   10 GiB** (two signed root slots ≈3 GiB each, the 2 GiB vault and margin).
   The installer refuses smaller partitions before formatting.  An existing EFI
   System Partition is found automatically on the same disk.  If none is
   found, the installer says so and finishes without writing a boot loader.

## Wizard steps

1. Choose a mode. There is **no default**: type `1` for Quick install or `2`
   for Advanced.
2. **Quick install (1)** asks for a whole disk, prints a warning, requires you
   to type `ERASE`, then creates a GPT disk with a 512 MiB ESP and an ANOS
   ext4 partition. Everything on the chosen disk is destroyed.
3. **Advanced (2)** lists partitions. `Select partition number` chooses the
   ANOS partition (not your Windows or data partition). `F` finds unallocated
   space of at least 11 GiB and creates a 512 MiB `ANOS_ESP` plus an ANOS
   carrier there without touching existing partitions. `D` opens Disk tools
   and `E` prepares a dedicated ESP from an existing partition.
4. `Type YES to continue` (Advanced) — the selected partition is formatted
   with `mkfs.ext4`; all other partitions are unchanged.
5. `Enter PIN (10–32 digits)` — repeat it. Remember it: the PIN opens the
   session vault and is not stored anywhere in clear text.
6. `OpenCode key (empty to skip)` — optional. If given, it is stored in the
   encrypted vault only.
7. The wizard copies the signed ANOS slot, creates the LUKS2 vault and writes
   `EFI/ANOS/BOOTX64.EFI` plus the loader entry (and writes an ANOS NVRAM
   entry when UEFI is available).
8. `Installation complete. Remove the USB stick and reboot.`


### Making space without Windows: Disk tools

If there is no free/unallocated space and Windows Disk Management cannot
shrink the system volume, choose **D** instead of a partition number at
the installer prompt.  `Disk tools` lists unmounted NTFS partitions; select
the Windows volume (e.g. C:), enter the number of GiB to free (default 12),
and type `SHRINK`.  The installer runs `ntfsresize` (with a `--no-action`
preflight), shrinks the partition with `parted`, and creates a new ANOS
partition.  Then select that new partition (about 12 GiB) in the list.

This requires a **clean NTFS volume and a complete Windows shutdown**
(hibernation / Fast Startup can make NTFS dirty, causing ntfsresize to
refuse).  BitLocker-encrypted volumes are not supported.  Only the selected
NTFS filesystem and the freed range are changed; other partitions stay
untouched.  The guided shrink was added in v73 and was exercised on the Acer Aspire
S5 Windows volume (v78–v79: 103 → 91 GiB → 90 GiB + ANOS partitions).

### Intel RAID0 (IMSM), e.g. Acer Aspire S5

Keep the firmware SATA mode at **RAID**.  The v74 installer and initrd ship
`mdadm 4.4` and mdadm udev rules: the installer runs
`mdadm --assemble --scan --run` before listing partitions, and the initrd does
the same before waiting for the ANOS carrier UUID.  Do **not** switch to AHCI
on an IMSM RAID0 installation: it hides the RAID array and therefore Windows
and its data.  This path was verified on the Acer Aspire S5 (Intel IMSM RAID0).

## First boot

Boot the target disk in UEFI mode. After a while the **Session Vault**
PIN gate appears (this gate is always English). Enter the PIN from the
installer. On a correct PIN the gate opens and the AI Shell starts with
the first-run settings page (network, Hiddify/VPN, OpenCode key). The main
interface defaults to English; Russian can be chosen there.

If the firmware does not pick up `EFI/BOOT/BOOTX64.EFI` from the ESP
automatically, add a UEFI boot entry for it in the firmware boot menu.
The installer (v58+) also calls `efibootmgr` to register an `ANOS` NVRAM
boot entry when running on UEFI; if that fails it continues, and the
`EFI/BOOT/BOOTX64.EFI` fallback still works.  When an existing Windows ESP
is found, the installer copies EFI/Microsoft to the ANOS ESP so that the
systemd-boot menu shows Windows Boot Manager.  This menu item was seen on
S5; booting Windows through it has not been separately verified.

## Verified configurations so far

- QEMU (q35, OVMF) — GPT target of 10.7 GiB (EFI 209.7 MB, ESP 256 MB,
  target 10.7 GiB): English wizard → installation → reboot → PIN gate →
  AI Shell.  v70 installs an ANOS NVRAM boot entry first in BootOrder.
- QEMU (q35, OVMF) — signed A/B update: arm candidate → reboot → PIN →
  ui-ready → confirm; unconfirmed candidate falls back to active; after
  confirm the superseded slot is removed automatically.  See
  `reports/stage-11/v70-cycle-qemu.md` (v70 → v71 → v72).
- QEMU (BIOS direct-kernel path) — smoke-tested before UEFI support.

- Real hardware: **Acer Aspire S5** (Intel IMSM RAID0, Windows dual boot):
  UEFI install (v83), separate ANOS ESP (md126p8), systemd-boot menu with
  ANOS and Windows Boot Manager, NTFS shrink (C: 103→90 GiB), UEFI A/B
  updates v88→v89, rollback v90→v89 and v90 confirmation after PIN.
  Secure Boot was not enabled/verified.  The 10 GiB minimum leaves room for
  two slots plus the 2 GiB vault; the installer refuses smaller partitions.
  See `reports/stage-11/` for the latest evidence.
