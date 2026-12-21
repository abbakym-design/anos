# Production v92 через gate (21.12.2026)

- Production v92 собран на Mac из v91 `recovery/build-v92.sh` (release
  private key). `firmware-package verify` с production pub — OK.
  Manifest sha256 `4820fffaa875…`, root `7b96d68986cf…`.
- Smoke workflow `ANOS update smoke (VDS)` on HEAD de55a55:
  run **50783983293 success**.
- `lab/update_gate.py 92 --channel canary` — PASS. Published to
  `anos-updates-canary` (201).
- `lab/update_gate.py 92 --channel stable` — PASS (canary manifest ==
  candidate). Published to `anos-updates` stable (201); served manifest
  sha256 4820fffa….
- Следующее действие: владелец на S5 открывает «Первый запуск» →
  «Обновление ANOS» → «Проверить обновления» → «Установить v92» →
  «Перезагрузить» → PIN. После confirm S5 снова должна стать v92.
