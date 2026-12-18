# A/B confirm/cancel: юнит-тесты состояния слотов (18.12.2026)

Добавлен `tests/scenarios/test_firmware_confirm.py` (3 теста):
- `confirm` отклоняется, если running generation != candidate;
- при совпадении candidate становится active, candidate очищается;
- `cancel` возвращает прежний active и убирает candidate;
- boot.cfg содержит одноразовый trial (`ready -> used`) и fallback на active.

Локально: `test_firmware_delta.py` 3/3 OK, `test_firmware_confirm.py` 3/3 OK.
CI теперь запускает оба (шаг «Firmware slot tests»).

Это проверка state-машины `firmware-package.update_slots`; реальный reboot
через GRUB/trial.env и прогон `confirm-ready` после chat-ready в QEMU/на
реальном Acer ещё НЕ выполнялись. Механизм на Acer не развёрнут.
