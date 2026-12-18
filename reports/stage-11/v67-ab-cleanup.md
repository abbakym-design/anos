# v67: автоочистка старого слота + blkid-fallback

- `firmware-package.update_slots`: после успешного `confirm` удаляется прежний
  active-слот (`_remove_slot`), после `cancel` — candidate. Это освобождает
  ~2.9G для следующего обновления на 10.7GiB разделе.
- `_vfat_partitions`: если lsblk отдал fstype=null (например, init=/bin/sh
  без udev), используется `blkid -o value -s TYPE <dev>`.
- Тесты `test_firmware_confirm.py` 4/4 OK.
- build v67: gen 78db80e9e5c41565a17a40290507f755d8fcde7e85e4597ca8401bee38cd8271,
  root db4da70e8f882637eb1e2a44f77bce6ebb821bdcbf29895865cc28c0833e8db5.
- QEMU-прогон v67 после этих правок ещё не делался (изменения покрыты unit-тестами).
