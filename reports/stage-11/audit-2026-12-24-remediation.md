# Аудит 24.12.2026 — исправления

| Замечание | Статус | Действие |
|---|---|---|
| P0: по Enter выбирается Quick | исправлено | нет значения по умолчанию; вопрос повторяется до 1/2 |
| P0: индекс int(answer)-1 | исправлено | `menu_item()` с диапазоном 1..N во всех 4 меню; тесты |
| P0: docs обещают partition-only | исправлено | README/docs/INSTALL: Quick стирает диск, Advanced — раздел |
| P1: gate/smoke не привязан к пакету | исправлено | actual-package QEMU smoke + workflow inputs version/manifest_sha; gate требует display_title с sha |
| P1: публикация удаляет ассеты заранее | исправлено | immutable `anos-update-vN` → проверка → rolling legacy → `channel.json` последним; v103 |
| P1: сбой snapshot state не блокирует | исправлено | снимок обязателен; ошибка отменяет install; тест |
| P1: any-version для старых клиентов | docs исправлено | docs/UPDATES: v100+ fallback; v99 — one-off full source |
| P2: CI/гейт не запускают все Python-тесты | исправлено | CI и gate: unittest discover по tests/scenarios + pypdf |
| P2: README/язык/сводка | частично | README/docs INSTALL: English default; сводную таблицу обновить позже |

Проверки после P0 и P1: Node 41/41, Python discovery 40/40, installer tests 7/7.

## Actual-package smoke validated (24.12)

Workflow run 51555622197 on HEAD 4764ac6, display_title содержит
manifest sha v102 `fda537f3…`. Он создал production-v91 target, поставил
настоящий production-подписанный v102 через full `arm` и подтвердил его
в QEMU (PIN → active v102). `update_gate.py 102 --channel canary` и
`--channel stable` после этого — PASS.

Остаётся P1: безопасная публикация через versioned staging и переключение
канала без предварительного удаления ассетов.


## Safe publish v103

- immutable release `anos-update-v103` с шестью ассетами; canary/stable rolling
  указывают на него через `channel.json` (`manifest_sha 358237ab…`).
- Первый запуск canary-публикации упал на 404 от GitHub сразу после upload
  manifest immutable release: скрипт остановился ДО изменения rolling-канала
  (старый указатель остался цел); после retry (6×10 c) публикация прошла.
- Автохук собрал и опубликовал installer v103.
