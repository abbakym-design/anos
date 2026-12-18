# Восстановление после удаления рабочей ветки (17.12.2026)

Владелец удалил папку `/Users/Pavel/KIMI/newmain/ANOS` (для освобождения места).
Вместе с ней удалена рабочая ветка `ANOS/ANOS-final`, в которой 16–17.12 шла
работа (v19–v32, отчёты stage-9 → stage-10, lab-скрипты).

## Что осталось

- `/Users/Pavel/KIMI/newmain/ANOS-final` — **первая копия от 16.12 ~18:50**,
  состояние после v18: в `image/out` только v17/v18; в `reports/stage-9` только
  status.md (16.12 18:04), acer-v10.md, nf1-measurement.md, qemu-v9.md,
  private-input.md. Нет ac2-voice, ac4-v30, ac16-acer, ac3-7-11-cloud,
  ac8-acer, ac15-uefi, min-config-v31, nf10, owner-steps. Нет stage-10.
  `agent/opencode/opencode.json` — старый (deny-all), `renderer.js` — без Enter.
- **Acer** жив и работает на **v32** (`68c58f4f…`): в его слоте
  `/run/anos-firmware/ANOS/slots/68c58f4f…/` лежат root.ext4 (3,05 ГБ),
  initrd.img, vmlinuz, manifest.* — актуальная версия файлов приложений.
- `888.txt.rtf` — экспорт всей переписки (2,24 МБ текста). Использован для
  восстановления `reports/stage-10/design.md`.

## План восстановления

1. Скачать слот v32 с Acer (root.ext4 → `recovery/v32/`), сверить SHA-256
   манифеста.
2. Починить права `opencode.json` (в v32 он 0600 root → киоск не читает,
   поэтому «OpenCode недоступен»): 0644.
3. Собрать v33: верити-дерево → initrd-дескриптор → manifest → подпись →
   дельта от v32 → `arm-delta` → перезагрузка → подтверждение слота.
4. Восстановить из переписки утраченные протоколы/скрипты по мере нужды.
5. Продолжить этап 10 по `design.md`.
