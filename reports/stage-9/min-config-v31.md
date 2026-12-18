# Минимальная конфигурация (4 ГБ, 2 ядра) на Acer · v31

16 декабря 2026. Временный GRUB-пункт «ANOS Min (4GB, 2cpu)» для активной
генерации v31: `mem=5916814K maxcpus=2` (штатный приём ANOS Lab; `mem=4G`
давало MemTotal лишь 2,39 ГБ из-за резервов iGPU/BIOS). Проверено:
`nproc=2`, `MemTotal 4 012 772 кБ`, zram 2 ГБ. После замеров grub.cfg
восстановлен из `grub.cfg.before-min-entry` (default=3, Min-пункта нет).

| Критерий | Результат на минимуме | Норма |
| --- | --- | --- |
| NF-1 | RTC-холодный старт: 12,10 с и 13,09 с (будильник → `ANOS_INITRD_SPLASH`) | ≤15 с |
| NF-2 | chatReady 20,13 с при немедленной разблокировке (mainStart 17,67 с) | ≤25 с |
| NF-3 | 30 синтетических вводов (CDP Input.insertText): max **24,5 мс**, p95 23,8, медиана 21,4 | ≤100 мс |
| NF-4 | сразу после `requestSubmit()` `#status` = «Ожидание ответа · opencode/deepseek-v4.1-flash» (синхронно, до await) | индикатор сразу |

## Найденный дефект и исправление (v31)
Первый мини-замер (v30) показал: initrd-цепочка i915 упала —
`video: Unknown symbol wmi_evaluate_method`, `i915: Unknown symbol
acpi_video_*`. Причина: в списке insmod `video` стоял раньше `wmi`
(зависимость из modules.dep). На обычном старте `wmi` успевала загрузиться
извне, на минимуме — нет; initrd-сплэш убит на 6,64 с, экран позже (root 9,77 с).

В v31 порядок взят топосортировкой modules.dep:
`drm → drm_buddy → drm_kms_helper → rc-core → cec → wmi → video →
i2c-algo-bit → ttm → drm_display_helper → i915`.
После исправления на минимуме: `Found SANDYBRIDGE` 4,18 с, инitrd-сплэш
5,39 с; на обычном старте без изменений (5,24–5,32 с).

Активен v31 (`d6c79741…`); слоты v30, v31, v8.
