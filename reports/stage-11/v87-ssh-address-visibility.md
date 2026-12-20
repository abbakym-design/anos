# v87 — SSH-строка не показывалась: /etc/anos-ssh 0700 vs anos-kiosk

После v86 (дважды переустановлен) владелец сообщил: Wi‑Fi есть, SSH нет.
USB проверен с Mac: ESP loader v86 (anos.generation=1e374…), т.е. вспышка
действительно v86.  Причина отсутствия строки SSH:
в записанном root `/etc/anos-ssh` была mode **0700 root**, а Electron
(anos-kiosk) вызывает `existsSync('/etc/anos-ssh/sshd_config')` → EACCES →
existsSync false → sshAddress=undefined → `<p id=lab-ssh>` hidden.
sshd本身 мог работать; скрыта была только地址.

v87:
- `/etc/anos-ssh` → mode 0755 root (файлы внутри по-прежнему host key 0600,
  authorized_keys 0600; config 0644);
- `snapshotLinks()` больше не зависит от existsSync: sshAddress = любой
  не-loopback IPv4; если сети нет — текст «SSH · подключите Wi‑Fi или Ethernet»;
- в v87 унаследованы v86 изменения: USB-панель все файлы, sshd key-only.

v87 gen 68f10c81a95aa2bef268ecf18ee06df799a4883f3b02224c868ce1d70d4ce530,
root 3a9f5492ecaca12a75c5af674e8a716ae54b36fc5e6b6b12b041ffea7da53174,
installer sha ad3611773bb817b46a40c16f3dcb7005f4be7ef2e0fc697541903284ae8d7d49.
