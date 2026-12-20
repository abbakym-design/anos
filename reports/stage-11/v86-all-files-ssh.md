# v86 — USB-панель показывает все файлы; временный SSH для диагностики

Владелец подтвердил работу v85 (меню появляется штатно; сообщение об
удалении дублей видел).  После переформатирования флешки файл в диалоге
виден, но VPN/OpenCode «не поднимаются» без сообщений — нужна живая
диагностика.

## Все файлы в USB-панели

- `usb_broker.py` inventory(): больше не фильтрует по FORMATS; панель
  «Флешка · файлов N · Показать» теперь показывает любые файлы
  (≤16 MiB, до 80, без скрытых). `total` = len(files), чтобы N совпадало.
- `peripherals.cjs` usbFiles(): убран fileTypes-фильтр. Выбор .txt теперь
  видим; Импорт в Верстак по-прежнему проверяет magic (PDF/JPG/MP4) —
  неподходящий файл вернёт «неподдерживаемый формат» (это не про
  VPN/OpenCode: они через отдельный файловый диалог).
- Для отладки: SSH возвращён как `anos-lab-sshd.service`:
  `/etc/anos-ssh/{sshd_config,host_ed25519,authorized_keys}` (host key
  прежний, pubkey = ~/.ssh/id_ed25519.pub), symlink в
  multi-user.target.wants. Конфиг: key-only root, без AllowUsers (раньше
  был ограничен 192.168.50.0/24); `sshAddress` теперь показывает и Wi‑Fi
  IP (любой не-loopback IPv4), а не только Ethernet.
- После установки v86 надо сообщить IP со строки «SSH · root@…»; далее
  `lab/acer-ssh.sh` с Mac (по умолчанию 192.168.50.55, known_hosts старый).
  Диагностика: journalctl -u anos-usb, /run/anos-usb, hiddify child,
  ошибки setup.importVpn/readOpenCodeKey после выбора файла.

v86: gen 1e374acdd58513f2ccea36f01409255e96247bc2677d011633f49199f3a034b8,
root b132c8de25110e587c339dc20770040de767f8a8cbcbd851f2ed284ad219c053,
installer sha f9ce5ce416fef183dd3a716c7eddbd54d46bf4148dd6b27c52d840c8dfb7a21b.
