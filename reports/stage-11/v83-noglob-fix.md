# v83 — ключевая ошибка: `set -efu` включает `-f` (noglob)

В `image/dracut/91anos-slots/attach-root.sh` строка 2 была `set -efu`.
В POSIX shell `-f` = **noglob** (отключает раскрытие шаблонов). Поэтому
`for md in /sys/block/md*` из v81/v82 получал литерал `/sys/block/md*`,
`test -e` был ложным и **partx/blockdev не выполнялись вообще**. Спасибо
владельцу за находку. (Установщик в Python这 unaffected; там recursion fix
v78 сработал и привёл к v79/80 установке.)

v83: перед циклом `set +f`, после — `set -f` (восстановить noglob).
В initrd присутствуют partx, blockdev, mdadm udev rules (v82), debug-вывод
при udev-таймауте.

v83 gen b06df2655ef00c0b4a3ffcba69b2375bb4788f0f65805df5bf1ba68129625ac9,
root 7b69a2dcde00b9c525d9183cee1ad085805b6065099fb23f8a2d36108bcff920,
installer sha 793b1e3216e026a23fccb75404ac8e84dcece32ca2e3973b9f3daaf03e1bf442.
Из-за переполнения диска удалены старые installer .img (v70-v82) в image/out
и /tmp (после сохранения sha-файлов); v83 остался.
