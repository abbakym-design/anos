const el = id => document.getElementById(id);
const a = el('first'), b = el('second'), statusText = el('status'), submit = document.querySelector('button');
el('name').textContent = window.wifi.name;
function update() {
  const size = new TextEncoder().encode(a.value).length;
  const valid = (size >= 8 && size <= 63) || /^[a-f0-9]{64}$/i.test(a.value);
  submit.disabled = !valid || a.value !== b.value;
  statusText.textContent = !valid ? 'Нужно от 8 до 63 байт или 64 цифры HEX.' :
    !b.value ? 'Повторите пароль во втором поле.' : submit.disabled ? 'Пароли пока не совпадают.' : 'Пароли совпадают. Нажмите «Сохранить на Acer».';
}
a.oninput = b.oninput = update;
document.querySelector('form').onsubmit = async ev => {
  ev.preventDefault();
  if (submit.disabled) return;
  submit.disabled = a.disabled = b.disabled = true;
  statusText.textContent = 'Сохраняю профиль…';
  const request = window.wifi.save(a.value);
  a.value = b.value = '';
  const ok = await request.catch(() => false);
  statusText.textContent = ok ? 'Профиль сохранён. Сейчас вернётся обычный экран ANOS.' : 'Сохранение не подтверждено. Сообщите об этом в чат на Mac.';
};
