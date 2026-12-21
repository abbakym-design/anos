# Автоматический update-smoke на self-hosted runner (21.12.2026)

Workflow `.github/workflows/anos-update-smoke.yml` — `workflow_dispatch`,
runs-on `[self-hosted, Linux, X64, anos-vds]`, timeout 45 мин.

Шаги: check out постоянного VDS-репозитория на GITHUB_SHA → `sudo python3
lab/ci/qemu_smoke_v92.py` → upload smoke-logs artifact.

Оркестратор: build v92 → rebless test-v91/v92 с test-public → build target →
arm → QEMU (fresh OVMF vars + LoaderEntryOneShot) → 120с ожидания гейта →
PIN через monitor sendkey → 20с screenshot → 90с ожидания chat-ready →
assert active=candidate → пересборка target → arm → boot candidate → 35с →
stop → boot same vars (one-shot consumed) → assert v91 generation.

**Run 50779500408 — success (2026-12-21).** Артефакт
`update-smoke-logs-50779500408` (screenshots, serial logs, vars). Покрыты
confirm v92 и rollback на v91, оба с test-ключом. Production ключ в CI не
используется. Для production-release gate этот прогон — тестовая репетиция.

Ограничения: self-hosted runner для workflow_dispatch; публикационный gate и
canary/stable ещё не подключены (следующий шаг).
