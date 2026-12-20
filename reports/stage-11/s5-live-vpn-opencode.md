# S5 live через SSH: VPN и OpenCode из файлов на флешке (20.12.2026)

SSH: root@192.168.50.102, hostname anos-acer; v88 (generation 3deb1d94…).
`/run/anos-usb/inventory.json` → volume ab44… label 999, files `hiddyfy.txt`
239 B (vless://…, no newline/whitespace/control), `opencode.txt` 51 B
(printable).  Пакеты AppleDouble `._*` скрыты.

Проверка тем же кодом оболочки (createSetup/importVpn в temp-vault):
IMPORT_OK; hiddify-core запущен; 127.0.0.1:12334 открыт; urllib через
HTTP-прокси получил 204 для http://cp.cloudflare.com/generate_204 и
https://www.google.com/generate_204.

OpenCode: key проходит `/^[\x21-\x7e]{1,512}$/`; запрос
https://opencode.ai/console/api/v1/models с Bearer → HTTP 200;
модель opencode/deepseek-v4.1-flash есть в каталоге.  (Python-запрос без
User-Agent получал 403 Cloudflare; Electron UA проходит.)

Дальше: было записано в РАБОЧИЙ vault `/run/anos-vault/session/data`
vpn.json и provider.json (тайно, без печати), оболочка перезапущена →
PIN-гейт.  После ввода PIN: hiddify-core запущен самой оболочкой
(`/run/anos-kiosk/anos-XSVLUU/hiddify-vRdcVT`), порт 12334, прокси 204;
chat.json/dialogue.json показывают успешный ответ модели на «Привет! Я в сети».
Итог: источники VPN/ключа валидны; импорт через код работает.

Не проверено: клик по новой кнопке «Импорт с USB» после v88 (в текущем
vault не было vpn/provider до нашей записи).  Если кнопка опять не сработает —
смотреть её возврат (dialog/filePaths/realpath).
