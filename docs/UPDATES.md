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
anos-update install           # download and arm an A/B candidate
anos-update install --source URL  # one-off source override
anos-update cancel             # cancel a pending candidate
```

`check` writes `/run/anos-update-status.json`. It compares the signed
manifest version with the active generation and refuses invalid or unsigned
manifests. `install` downloads `vmlinuz`, `initrd.img`, and first tries
`root.delta.gz` through `firmware-package arm-delta`. A block delta only
matches one exact previous root: if it is absent or does not fit, v100+
falls back to the compressed complete root `root.ext4.zst`, unpacks it and
arms it through the normal `firmware-package arm` (the SHA256 is still
checked against the signed manifest). A legacy source may instead provide
an uncompressed `root.ext4`; that path also works in older clients.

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

### Version compatibility

The automatic `root.ext4.zst` fallback exists since **v100**. A device on
v100 or newer can therefore skip releases directly to the latest stable.
Devices on v99 and older do not understand zstd fallback: v99 can be moved
to v100 only through the one-off full `root.ext4` source override (for
example `anos-update install --source URL` as used on the lab device), after
which ordinary updates work. This limitation is why the channel must not
claim fully automatic skips from pre-v100 versions.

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

In the AI Shell v90+ the «Первый запуск» → «Обновление ANOS» block shows the active version and offers «Проверить обновления», «Установить vN» and «Перезагрузить». The UI calls `anos-update` through the existing `anos-root` broker.

### Safe publishing (v103)

`lab/publish-update-github.sh <version>` now: (1) uploads the complete signed package to an
immutable `anos-update-vN` GitHub release and verifies its manifest; (2) updates the rolling
`anos-updates[-canary]` assets for older clients; (3) last switches `channel.json` to point to the
immutable release (`base`, `manifest_sha256`). New clients read `channel.json` first and fall back
to the legacy manifest when it is absent. A failure before the pointer switch leaves the old
pointer intact. Overwriting legacy assets is still best-effort for pre-v103 clients, but the
new channel is never partly updated. Every stable also builds and publishes a bootable installer
as the rolling `anos-installer` release (compressed image plus `SHA256SUMS.txt`).

## Каналы и обязательный gate (21.12.2026)

Обновления публикуются только после прохождения gate:

- `ANOS_CHANNEL=canary lab/publish-update-github.sh 92` — тестовый канал
  `anos-updates-canary`.  Устройство подключается к нему, указав в
  `/etc/anos/update.json` URL `.../releases/download/anos-updates-canary`;
  по умолчанию остаётся stable `anos-updates` (URL `.../download/anos-updates`).
- `ANOS_CHANNEL=stable lab/publish-update-github.sh 92` — stable.  Перед
  этим в canary должен лежать **тот же самый** manifest.

Оба вызова запускают `lab/update_gate.py`: проверка production-подписи
`manifest.json` и payload (`firmware-package verify`), совпадение версии,
Node-сценарии, compileall, полный Python discovery (`unittest discover -s tests/scenarios`) и **зелёный
self-hosted workflow `anos-update-smoke` на текущем HEAD**. Для stable
дополнительно требуется, чтобы manifest canary совпадал с кандидатом.
Без успешного gate скрипт публикации завершается ошибкой.

`anos-update-smoke` запускается только вручную (`workflow_dispatch`) на
runner `anos-vds`. Базовый прогон проверяет сборку → test-подпись →
QEMU/KVM confirm/rollback с тестовым ключом.

Для фактического пакета перед gate: `python3 lab/dispatch-smoke.py VERSION
[VDS_PACKAGE_PATH]` передаёт в workflow `version`, `manifest_sha256` и
`package_dir`. Actual-package шаг строит target из production-подписанной v91,
ставит именно этот пакет production-подписью и подтверждает его в QEMU.
`update_gate.py` теперь требует успешный workflow-run на HEAD, в
`display_title` которого стоит sha256 manifest.json этого пакета. Production
private-ключ на VDS не попадает.

### Подтверждение и доступность сети (v94)

С v94 подтверждение слота запускается по локальному `ui-ready`: когда после
PIN реально показан экран чата, независимо от доступности OpenCode/VPN.
Поэтому истёкшая подписка VPN больше не блокирует confirm. Недоступный
OpenCode показывается отдельно: кнопка «Проверить подключение» периодически
недоступна, а кнопка «Отправить» неактивна. Экран PIN-гейта — английский,
только PIN и восстановление доступа через сброс Сейфа.

### Если после PIN статус долго «ожидает подтверждения» (v93 и раньше)

До v94 подтверждение требовало `chat-ready` и доступного OpenCode. Если
VPN/подписка не работала, слот оставался кандидатом. Обновление VPN (можно
через USB) восстанавливало подтверждение. В v94 это ограничение снято.
