# Критический разрыв: A/B-обновление и systemd-boot установщика (18.12.2026)

Найдено при подготовке реального reboot-цикла.

- `firmware-package.py` после arm-delta пишет `ANOS/slots/boot.cfg`
  (формат GRUB: `load_env --file … anos_trial`, `set …, save_env`, `linux`/`initrd`,
  `probe --fs-uuid --set=anos_carrier`). Это же использует confirm-ready
  (active=candidate) и откат после `trial used`.
- Но UEFI-установщик v55..v59 пишет **systemd-boot**:
  `loader/entries/anos.conf` с ЖЁСТКО зашитым `anos.generation=<active>`
  (и `anos.root_sha256`). Он не читает `boot.cfg`.
- В `firmware-package.publish_config` нет кода, который обновлял бы
  `loader/entries/anos.conf`; в дереве вообще нет упоминания loader-editors
  (`grep loader.conf/anos.conf` — только installer).
- Следствие: на системе, установленной нашим UEFI-установщиком, 
  `anos-update install` развернёт кандидата в `slots/` и сделает boot.cfg,
  но systemd-boot при перезагрузке загрузит СТАРУЮ generation по статическому
  entry. Обновление «не переключится»; тесты state-машины это не ловили
  (они про `update_slots`, не про реальный loader).

## Предлагаемое исправление (v60+)

Нужен мост «firmware-package → systemd-boot»:
1. Установщик сохраняет идентификатор ESP (UUID раздела) в root,
   например `/etc/anos/esp.json`, и создаёт `loader/entries/anos.conf`.
2. При arm: запись `loader/entries/anos-candidate.conf` для кандидата и
   `LoaderEntryOneShot` (через `bootctl set-oneshot` или EFI-переменную).
   У systemd-boot есть `/loader/loader.conf` default=anos (active). 
3. После успешного `confirm`: переписать `anos.conf` на candidate (или
   дефолт поменять), удалить candidate entry.
4. Если candidate не дожил до confirm: one-shot использован, следующий
   запуск по умолчанию вернёт старый active (аналог `trial used`).
   Дополнительно можно использовать systemd-boot boot counting.
5. Тест: QEMU/OVMF установленная v59 → arm v60 (та же root, version 60) →
   reboot → candidate boot → chat-ready → confirm; отдельно неудачный
   candidate → возврат active.

Требуется отдельная реализация и прогон; сейчас п.3 механизм готов
теоретически/юнит-тестами и в старой GRUB-ветке Acer, но не в новом
UEFI-установщике. Это блокирует «подписанный A/B + подтверждение/откат»
для установленного UEFI-продукта.
