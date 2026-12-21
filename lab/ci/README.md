# lab/ci — QEMU update smoke (VDS self-hosted runner, 21.12.2026)

Эти скрипты — перенос рабочего ручного VDS-прогона v91→v92 в `lab/ci/`.
Они используют постоянные фикстуры на VDS в `/home/pavel/anos-ci`
(`base/`, `keys/`, `work/`, `repo/`, `deps/`). Пока запускаются вручную;
следующий шаг — workflow на self-hosted runner и gate публикации.

Порядок (test key only, production private key на VDS отсутствует):

1. `build-v92-ci.sh` — Linux-сборка v92 из base v91 (debugfs, verity, initrd,
   манифест test-ключом).
2. `ci_rebless.py` — ... (путь к тестовым пакетам) пересборка test-base v91 и
   v92, чтобы в root был test-public.pem; пересчёт verity/initrd/манифест.
3. `ci_make_v91_target_test.py` — target-диск v91 с known-PIN vault,
   systemd-boot, per-gen initrd/vmlinuz.
4. `ci_arm_v92.py <target.img>` — arm v92 через update_slots; подмена
   SYSTEMD_BOOT_ESP/carrier и `__globals__` (на хосте нет `/proc/cmdline`
   с anos.carrier); LoaderEntryOneShot в OVMF VARS ставится отдельно
   через virt-fw-vars (см. отчёт).
5. QEMU/OVMF/KVM: boot → PIN → chat ready → confirm; отдельный target для
   rollback.

Подробности и хеши: `reports/stage-11/vds-build-v92.md`.
