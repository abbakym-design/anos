# Этап 11 — итоговая сверка (20.12.2026)

- (2) Облачные state v5–v9 приняты: см. reports/stage-10/cloud-v5-v9-review.md.
- (1) «Пробная вкладка» удалена полностью: reports/stage-11/catalog-removal.md;
  поиск «Пробная вкладка» по apps/services/image пуст; тест-страж есть.
- (3) Обновления: timer + `anos-update check/install`; подпись Ed25519;
  A/B + LoaderEntryOneShot. На S5: v88→v89 confirm (слот v88 удалён);
  v90 candidate → PIN не введён → power cycle → v89 (откат);
  v90 → PIN → confirm (active 90, candidate null, слот v89 удалён).
  State (Wi‑Fi/VPN/OpenCode) сохранился. GitHub channel anos-updates,
  UI-блок «Обновление ANOS» в v90. Исправлены: TLS verify, дисковая
  staging, рекурсивный ESP search, per-generation initrd/vmlinuz.
- (4) UEFI installer: реальный Acer Aspire S5 установлен (v83), выбор
  раздела C: через ntfsresize/parted, отдельный ANOS ESP, systemd-boot меню
  ANOS/Windows, BootOrder, English wizard; QEMU-прогоны + S5.
- (5) GitHub: abbakym-design/anos, Apache-2.0; README/LICENSE/SECURITY/
  CONTRIBUTING/CHANGELOG/docs, CI, релизы (v0.1.0-alpha.1/.2 + rolling
  anos-updates). Последний main = 0e9da02.
- Тесты: node 35/35; firmware delta 3/3, confirm 4/4, installer disk tools 4/4.

Осталось: только визуально увидеть новый UI-блок (v90) — блок включён в
образ и unit-тесты/сборка проходят; он не входит в исходный DoD.
