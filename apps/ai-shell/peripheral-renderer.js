'use strict';

const peripheralNode = id => document.getElementById(id);
const usbNotice = peripheralNode('usb-notice');
const printerStatus = peripheralNode('printer-status');
const scannerStatus = peripheralNode('scanner-status');
const printerURI = peripheralNode('printer-uri');

function renderUSB(volumes) {
  usbNotice.hidden = !volumes.length;
  const count = volumes.reduce((sum, volume) => sum + (Number(volume.total) || 0), 0);
  usbNotice.textContent = 'Флешка · файлов ' + count + ' · Показать';
  peripheralNode('usb-status').textContent = volumes.length
    ? 'Чтение с носителя. Для переноса выберите файл.'
    : 'Съёмные диски с документами пока не обнаружены.';
  peripheralNode('usb-files').replaceChildren(...volumes.flatMap(volume => volume.files.map(file => {
    const row = document.createElement('li');
    const select = document.createElement('button');
    select.type = 'button';
    select.textContent = [file.name, volume.label, /\.pdf$/iu.test(file.name) ? untrustedPDF : '']
      .filter(Boolean).join(' · ');
    select.addEventListener('click', () => wbAction(() => window.shell.importUSB(volume.id, file.name)));
    row.append(select);
    return row;
  })));
}
window.shell.onUSB(renderUSB);
window.shell.usbVolumes().then(renderUSB);

usbNotice.addEventListener('click', () => {
  const panel = peripheralNode('workbench-panel');
  if (panel.hidden) peripheralNode('workbench-toggle').click();
  peripheralNode('wb-peripherals').open = true;
  peripheralNode('wb-peripherals').scrollIntoView({ block: 'nearest' });
});

async function peripheralAction(status, action, success) {
  try {
    const result = await action();
    if (result?.error) status.textContent = result.error;
    else if (success) status.textContent = success(result);
  } catch {
    status.textContent = 'Устройство не ответило. Проверьте адрес и сеть.';
  }
}

peripheralNode('printer-find').addEventListener('click', async () => {
  const printers = await window.shell.discoverPrinters();
  const select = peripheralNode('printer-list');
  select.replaceChildren(new Option('Выберите принтер', ''), ...printers.map(printer => new Option(printer.name, printer.uri)));
  select.hidden = !printers.length;
  printerStatus.textContent = printers.length ? 'Найдено принтеров · ' + printers.length
    : 'Можно ввести IPP-адрес принтера вручную.';
});
peripheralNode('printer-list').addEventListener('change', event => { printerURI.value = event.target.value; });
peripheralNode('printer-check').addEventListener('click', () => peripheralAction(printerStatus,
  () => window.shell.checkPrinter(printerURI.value),
  printer => printer.name + (printer.accepting ? ' · Принимает PDF' : ' · Задания временно не принимаются')));
const previewDialog = peripheralNode('print-preview-dialog');
const previewPage = peripheralNode('print-preview-page');
peripheralNode('print-preview-close').addEventListener('click', () => previewDialog.close());
previewDialog.addEventListener('close', () => { previewPage.width = 0; previewPage.height = 0; });
peripheralNode('printer-preview').addEventListener('click', () => peripheralAction(printerStatus, async () => {
  const result = await window.shell.previewPrint();
  if (result?.error) return result;
  try {
    const bitmap = await createImageBitmap(new Blob([result.bytes], { type: 'image/png' }));
    previewPage.width = bitmap.width;
    previewPage.height = bitmap.height;
    previewPage.getContext('2d').drawImage(bitmap, 0, 0);
    bitmap.close();
    if (!previewDialog.open) previewDialog.showModal();
    printerStatus.textContent = '';
  } catch {
    return { error: 'Не удалось открыть предпросмотр.' };
  }
}));
peripheralNode('printer-print').addEventListener('click', () => peripheralAction(printerStatus, async () => {
  const printer = await window.shell.checkPrinter(printerURI.value);
  if (printer?.error) return printer;
  return window.shell.printPDF();
}));
peripheralNode('scanner-start').addEventListener('click', () => peripheralAction(scannerStatus,
  () => window.shell.scanPage(peripheralNode('scanner-uri').value),
  () => 'Страница сохранена на Верстаке.'));
