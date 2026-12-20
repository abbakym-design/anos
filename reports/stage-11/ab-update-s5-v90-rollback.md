# S5 rollback v90 → v89 подтверждён (20.12.2026)

- После v89→v90 (UI) `anos-update install` watcher установил candidate
  `ba6f6744…`, entry per-generation, LoaderEntryOneShot.
- Перезагрузка → b936… candidate (после PIN не вводился) → power cycle.
- После power cycle: `anos.generation=313e1259…` (v89), uptime 2 min.
  `LoaderEntryOneShot` отсутствует (потреблён). Candidate в boot.cfg ещё
  был; это нормально: откат系统d-boot по умолчанию на active, состояние
  кандидата требует явного cancel.
- Далее: `anos-update cancel` (rc0) → candidate null; попытка `install`
  через GitHub упёрлась в TLS handshake timeout (сеть в момент блокировки
  сейфа пропала); переключили локальный HTTP на v90 и watcher ждёт PIN.
- Вывод: откат (one-shot) на реальном S5 работает; для подтверждения v90
  осталось снова поставить кандидат и ввести PIN.
