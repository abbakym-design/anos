# v79 — parted resizepart под PTY: подтверждение предупреждения

На S5 v78 юзер успешно выполнил D → C (103.0 GiB) → 12 GiB → SHRINK.
ntfsresize успешно уменьшил NTFS до **97 757 688 320 байт** (97758 MB), но
следующий `parted -s ... resizepart ...` завершился ошибкой:
«ntfsresize succeeded but the partition table could not be changed».

Причина в parted 3.6 (parted.c:1910): после уменьшения он бросает
PED_EXCEPTION_WARNING/PED_EXCEPTION_YES_NO; c `--script` exception_handler
возвращает PED_EXCEPTION_UNHANDLED (ui.c exception_handler) → resizepart
прерывается, даже если в командной строке всё верно.
v79: `_parted_resizepart()` запускает parted без -s на PTY и, увидев
«are you sure», пишет `Yes\n`; возвращает (rc, output, answered).
QEMU-проверка (v79 init-shell, фиктивный /dev/vdb 1 GB): создана GPT-партиция
200 MiB; helper с end=204800 ответил Yes, rc=0, vdb1 стала 103 809 536 байт.
Работает.

Текущее состояние C: NTFS уменьшен до 91.0 GiB, а партиция в GPT пока
103.0 GiB. **v78 больше не запускать** (повтор встанет на тот же warning).
Загрузить v79 → D → C → 12 GiB → SHRINK: ntfsresize будет no-op (size уже
равен), затем PTY-parted примет Yes, создаст md126p7 ~12 GiB. Потом выбрать
новый раздел, YES, PIN, ключ, установка.

v79: gen f885c1047275d6d93eec00b91e9882df954444c9b0933ad755a3ce71ed1ae56b,
root a12ba9a70c1f1bce1b5a5000c6421af89714d0eaddf2ff294f1731cf5c63a745,
installer sha 51b1d73808d89fa32f07e6e3f0e56d2ac693741cb543a9f29db75f0ce66a7e11.
