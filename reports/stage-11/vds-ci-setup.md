# VDS elba-hel: среда для CI/QEMU (21.12.2026)

- Хост: Debian 12 (bookworm), `elba-hel`, 168.113.155.78, ключ `pavel`,
  sudo NOPASSWD.
- Фактические ресурсы после «обновления»: **3 vCPU, 3.8 GiB RAM, диск 20 GB
  (5.3 GB free после установки), swap 2 GiB**.  Ожидалось 4 vCPU / 8 GB / 80 GB —
  апгрейд применился не полностью (1 CPU добавился, RAM/диск нет); нужно
  проверить у провайдера.
- `pavel` добавлен в группу kvm; `/dev/kvm` читается, тестовый QEMU с
  `-enable-kvm` стартует.
- Установлено: qemu-system-x86 7.2.22, ovmf, e2fsprogs, dosfstools, zstd,
  openssl (node уже 22.23.5).
- GitHub Actions runner 2.339.1 зарегистрирован как repo-level
  self-hosted runner `elba-hel` с labels `self-hosted, Linux, X64, anos-vds`;
  systemd unit actions.runner.... active (online в API).
- Добавлен manual workflow `.github/workflows/vds-env-check.yml`;
  workflow_dispatch run 50757039193 → success (хост, qemu, kvm, OVMF,
  checkout).  Публичный PR-код на runner не запускается: только этот
  workflow_dispatch (или будущий push-main gate).
- Не сделано из-за диска: base root.ext4 v91 (~3 GB, zstd ~0.96 GB) на VDS
  ещё не загружен; полноценный build+QEMU smoke-job будет после апгрейда
  диска/RAM.
