# Signed base-image updates

ANOS updates the base image (kernel, initrd, modules and firmware files) as
a signed A/B candidate.  User state, the vault and application data are not
part of the update and stay in place.

## Configuration

`/etc/anos/update.json` (root-owned):

```json
{
  "url": "https://updates.example.org/anos",
  "user": "optional-basic-auth-user",
  "password": "optional-basic-auth-password"
}
```

The endpoint serves `manifest.json` and the detached Ed25519 signature
`manifest.sig`.  The manifest is signed with the release key whose public
part is installed as `/etc/anos/firmware-release.pem`.

The default v90+ channel is the rolling GitHub release `anos-updates`:
`https://github.com/abbakym-design/anos/releases/download/anos-updates`.
Kernel and initrd are stored per generation in `/ANOS/<generation>/` on
the ESP (never one shared initrd: its verity descriptor differs per root).

## Operator commands

```sh
anos-update status              # current state / available update
anos-update check               # verify manifest + signature
anos-update check --quiet       # used by the timer and vault broker
anos-update install <version>   # download and arm an A/B candidate
anos-update cancel             # cancel a pending candidate
```

`check` writes `/run/anos-update-status.json`.  It compares the signed
manifest version with the active generation and refuses invalid or
unsigned manifests.  `install` downloads `vmlinuz`, `initrd.img` and
`root.delta.gz` (or the full `root.ext4`) and arms the candidate through
`firmware-package arm-delta`.

## Flow

1. `anos-update-check.timer` runs a periodic automatic check (and the vault
   broker triggers a quiet check after applying the state layer).
2. The user starts the update manually from the chat after seeing the
   "update available" notice.
3. The new generation is written as an A/B candidate.  On reboot the boot
   chain verifies its signature and hashes.
4. The operator confirms the new generation; if it does not work or is not
   confirmed, the previous generation can be selected again (rollback).
5. The vault and the state layer are applied after unlocking, independent
   of which A/B generation is active.

The mechanism was verified against a synthetic v53 → v54 carrier and an
unsigned/signed manifest test; see `reports/stage-11/update-mechanism.md`.
It was then exercised on the real Acer Aspire S5: v88→v89 confirm, v90
rollback (no PIN) and v90 confirm after PIN, with state preserved.

## Requirements for update publishers

- Keep the release private key offline; publish only its public key in the
  image at build time.
- The loader fetches the detached Ed25519 signature as `manifest.sig`
  (not `manifest.json.sig`).  See `reports/stage-11/update-design.md`.
- Bump `version`; the generation is derived from the signed manifest bytes.
- Never modify an existing generation in place — publish a new one.

## systemd-boot installations (v60+)

The UEFI installer uses systemd-boot on the ANOS ESP.  `firmware-package`
finds that ESP by scanning vfat partitions (recursively, for IMSM RAID),
mounts it temporarily and keeps entries under `loader/entries/`: `arm` adds
`anos-candidate.conf` with the candidate's own `/ANOS/<generation>/vmlinuz`
and `initrd.img` and sets `LoaderEntryOneShot`; `confirm` promotes the
candidate to `anos.conf`; `cancel` (or a consumed one-shot after a failed
boot) leaves the default on the previous generation.  The real S5 cycle
(v88→v89 confirm, v90 rollback and confirm) exercised this state machine.

In the AI Shell v90+ the «Первый запуск» → «Обновление ANOS» block shows the active version and offers «Проверить обновления», «Установить vN» and «Перезагрузить». The UI calls `anos-update` through the existing `anos-root` broker. Publishing a release: `lab/publish-update-github.sh <version>` replaces the five assets in the rolling `anos-updates` gate.
