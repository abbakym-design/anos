# v105 — evaluation VM image (QEMU/OVMF)

- Source: `target-v91-actual.img` left by actual-package smoke v105 — production-signed,
  one active v105 slot, 512 MiB ANOS_ESP, known PIN 1234567890, 12 GiB disk.
- Converted `qemu-img convert -c -O qcow2` → 2.4 GiB. Split for GitHub's
  2 GiB asset limit: part-00 1.3G, part-01 1.2G; SHA256SUMS.txt lists both
  parts and the joined qcow2 (`81171fef…`). README.txt + docs/VM.md.
- GitHub release `anos-vm` (id 497297873): all four assets uploaded.
- Verified with a FRESH OVMF variable store (no prior NVRAM entry):
  ESP fallback → v105 PIN gate → PIN 1234567890 → English AI Shell.
  Then verified the converted qcow2 itself (`qemu-img check` OK,
  `-snapshot`, fresh NVRAM) through the same PIN→shell path.
- The image has no OpenCode key or VPN profile. PIN is public, evaluation only.
- VM package size: 2.4 GiB; virtual disk 12 GiB; compressed qcow2.
- Screenshots: v105-vm-pin.png, v105-vm-shell.png.

## Проверка на Mac (25.12, Apple Silicon)

- Скачаны обе части из GitHub, SHA256 совпал; `cat` → qcow2 (2.39 GiB), `shasum -a 256 -c` OK.
- Homebrew QEMU 11.2.0 (arm64) после install; нет x86_64 vars, поэтому использована пара
  OVMF_CODE_4M.fd/OVMF_VARS_4M.fd из Ubuntu (та же, что на VDS), pflash + TCG.
- Загрузка: ANOS splash → English Session Vault → PIN 1234567890 → AI Shell.
- Проверено, что `-bios` только с edk2-x86_64-code.fd без разрешения чтения не сработал; рабочий вариант — pflash-пара OVMF 4M.
- VM остановлена после проверки.
