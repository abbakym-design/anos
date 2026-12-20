# v88 — SSH отвечает, но Permission denied: authorized_keys не записались

После установки v87 S5 получил 192.168.50.102. Подключение с Mac по
lab/acer-ssh.sh дошло до sshd (**Permission denied (publickey)**) — значит
сеть, sshd и host key правильные. Причина: в build-v86/v87 путь к публичному
ключу был ошибочно `/Users/Pavel/KIMI/.ssh/id_ed25519.pub` (не существует),
debugfs `write` молча не создал файл; `/etc/anos-ssh/authorized_keys`
отсутствовал → sshd отклонял ключ.

v88: путь `/Users/Pavel/.ssh/id_ed25519.pub`, файл 87 байт, 0600, проверен
dump'ом. Всё остальное как v87 (0755 /etc/anos-ssh, sshAddress без
existsSync, USB-панель показывает все файлы, sshd key-only).

v88 gen 3deb1d94c6e4287899659cb3698851a49449466e2e92ff90066f4bc1cc5410dc,
root de49cbf40055db45af353e6aa41e01478f5a200cfce4cefa0d40e456b9e4fea9,
installer sha 44e653c7c46fcdddf27c985cb038612c9b790d4162eae87bfc7ecd071b68ef18.

После v88: SSH root@192.168.50.102, проверить journalctl -u aos-usb анalogue
anos-usb, /run/anos-usb, запуск hiddify/OpenCode вручную после импорта.
