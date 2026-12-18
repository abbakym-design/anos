'use strict';

const http = require('node:http');
const https = require('node:https');
const { randomInt } = require('node:crypto');
const { execFile } = require('node:child_process');
const { constants, readFileSync, lstatSync } = require('node:fs');
const { open } = require('node:fs/promises');
const { dirname, join, extname } = require('node:path');
const { promisify } = require('node:util');

const run = promisify(execFile);
const max = 16 * 1024 * 1024;
const fileTypes = new Set(['.jpg', '.jpeg', '.pdf', '.mp4']);

function endpoint(value, schemes) {
  if (typeof value !== 'string' || value.length > 1000) throw new Error('Проверьте адрес устройства.');
  let url;
  try { url = new URL(value); } catch { throw new Error('Проверьте адрес устройства.'); }
  if (!schemes.includes(url.protocol) || !url.hostname || url.username || url.password || url.search || url.hash) {
    throw new Error('Проверьте адрес устройства.');
  }
  return url;
}

function request(url, method, body, type, limit, ms = 10000, signal) {
  return new Promise((resolve, reject) => {
    const transport = url.protocol === 'https:' ? https : http;
    const deadline = AbortSignal.timeout(ms);
    const client = transport.request(url, {
      method, signal: signal ? AbortSignal.any([signal, deadline]) : deadline,
      headers: body ? { 'Content-Type': type, 'Content-Length': body.length } : {},
    }, response => {
      let size = 0;
      const parts = [];
      response.on('data', chunk => {
        size += chunk.length;
        if (size > limit) client.destroy(new Error('Устройство вернуло слишком большой ответ.'));
        else parts.push(chunk);
      });
      response.on('end', () => resolve({ status: response.statusCode, headers: response.headers, body: Buffer.concat(parts) }));
      response.on('error', reject);
    });
    client.on('error', reject);
    client.end(body);
  });
}

function ippAttribute(tag, name, value) {
  const key = Buffer.from(name);
  const bytes = Buffer.isBuffer(value) ? value : Buffer.from(value);
  const sizes = Buffer.alloc(5);
  sizes[0] = tag;
  sizes.writeUInt16BE(key.length, 1);
  sizes.writeUInt16BE(bytes.length, 3);
  return Buffer.concat([sizes.subarray(0, 3), key, sizes.subarray(3), bytes]);
}

function ippMessage(operation, requestId, url, fields, file) {
  const header = Buffer.alloc(9);
  header[0] = 1;
  header[1] = 1;
  header.writeUInt16BE(operation, 2);
  header.writeUInt32BE(requestId, 4);
  header[8] = 1;
  return Buffer.concat([header,
    ippAttribute(0x47, 'attributes-charset', 'utf-8'),
    ippAttribute(0x48, 'attributes-natural-language', 'ru'),
    ippAttribute(0x45, 'printer-uri', url.href),
    ...fields.map(parts => ippAttribute(...parts)),
    Buffer.from([3]), file || Buffer.alloc(0)]);
}

function ippResponse(body, requestId) {
  if (body.length < 9 || body.readUInt32BE(4) !== requestId || body.readUInt16BE(2) >= 0x0400) {
    throw new Error('Принтер не принял запрос IPP.');
  }
  let index = 8;
  let attribute = '';
  const result = {};
  function next(length) {
    if (index + length > body.length) throw new Error('Повреждён ответ IPP.');
    const bytes = body.subarray(index, index + length);
    index += length;
    return bytes;
  }
  const names = new Set(['printer-name', 'document-format-supported', 'printer-is-accepting-jobs', 'job-id']);
  while (index < body.length) {
    const tag = next(1)[0];
    if (tag === 3) return result;
    if (tag < 0x10) {
      attribute = '';
      continue;
    }
    const key = next(next(2).readUInt16BE());
    if (key.length) attribute = key.toString('utf8');
    const value = next(next(2).readUInt16BE());
    if (!names.has(attribute)) continue;
    const decoded = tag === 0x21 && value.length === 4 ? value.readInt32BE() :
      tag === 0x22 ? value[0] === 1 : value.toString('utf8');
    (result[attribute] ??= []).push(decoded);
  }
  throw new Error('Ответ IPP не завершён.');
}

async function ipp(uri, op, fields, file) {
  const printer = endpoint(uri, ['ipp:', 'ipps:']);
  const target = new URL((printer.protocol === 'ipps:' ? 'https://' : 'http://') +
    printer.hostname + ':' + (printer.port || '631') + printer.pathname);
  const id = randomInt(1, 0x7fffffff);
  const reply = await request(target, 'POST', ippMessage(op, id, printer, fields, file), 'application/ipp', 512 * 1024);
  if (reply.status !== 200 || !reply.headers['content-type']?.startsWith('application/ipp')) {
    throw new Error('Устройство не отвечает по IPP.');
  }
  return ippResponse(reply.body, id);
}

async function printerInfo(uri) {
  const names = ['printer-name', 'document-format-supported', 'printer-is-accepting-jobs'];
  const reply = await ipp(uri, 0x000b, names.map((name, i) => [0x44, i ? '' : 'requested-attributes', name]));
  const name = (reply['printer-name']?.[0] || new URL(uri).hostname).toString().slice(0, 120);
  return { uri, name, pdf: reply['document-format-supported']?.includes('application/pdf') === true,
    accepting: reply['printer-is-accepting-jobs']?.[0] === true };
}

async function printPDF(uri, file, name) {
  const info = await printerInfo(uri);
  if (!info.pdf || !info.accepting) throw new Error('Принтер сейчас не принимает PDF.');
  const result = await ipp(uri, 0x0002, [
    [0x42, 'requesting-user-name', 'ANOS'], [0x42, 'job-name', name], [0x49, 'document-format', 'application/pdf'],
  ], file);
  const id = result['job-id']?.[0];
  return { status: Number.isInteger(id) ? 'Принтер принял задание № ' + id : 'Принтер принял задание.' };
}

async function discoverPrinters() {
  let stdout;
  try { ({ stdout } = await run('/usr/bin/avahi-browse', ['-rtp', '_ipp._tcp'], { timeout: 5000, maxBuffer: 150000 })); }
  catch { return []; }
  const printers = new Map();
  for (const row of stdout.split('\n')) {
    const fields = row.split(';');
    if (fields[0] !== '=' || fields.length < 9 || !/^\d{1,5}$/u.test(fields[8])) continue;
    const address = fields[7];
    if (!/^\d{1,3}(?:\.\d{1,3}){3}$/u.test(address)) continue;
    const queue = /"rp=([A-Za-z0-9._/-]+)"/u.exec(fields.slice(9).join(';'))?.[1];
    if (!queue || queue.split('/').includes('..')) continue;
    const uri = 'ipp://' + address + ':' + fields[8] + '/' + queue.replace(/^\/+/, '');
    if (printers.size < 12) printers.set(uri, { uri, name: fields[3].replace(/\\032/g, ' ').slice(0, 100) });
  }
  return [...printers.values()];
}

async function scan(page, signal) {
  const base = endpoint(page, ['http:', 'https:']);
  const folder = base.pathname.replace(/\/+$/, '') || '/eSCL';
  const address = part => new URL(folder + '/' + part, base);
  const caps = await request(address('ScannerCapabilities'), 'GET', null, '', 512 * 1024, 10000, signal);
  if (caps.status !== 200 || !caps.body.includes(Buffer.from('ScannerCapabilities'))) throw new Error('Не получены возможности eSCL.');
  const pdf = caps.body.includes(Buffer.from('application/pdf'));
  const format = pdf ? 'application/pdf' : 'image/jpeg';
  if (!caps.body.includes(Buffer.from(format))) throw new Error('Сканер не поддерживает PDF или JPEG.');
  const xml = Buffer.from(`<?xml version="1.0" encoding="UTF-8"?>
<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
<pwg:Version>2.0</pwg:Version><pwg:InputSource>Platen</pwg:InputSource>
<pwg:DocumentFormat>${format}</pwg:DocumentFormat><scan:DocumentFormatExt>${format}</scan:DocumentFormatExt>
<scan:ColorMode>RGB24</scan:ColorMode><scan:XResolution>300</scan:XResolution><scan:YResolution>300</scan:YResolution>
<pwg:ScanRegions><pwg:ScanRegion><pwg:Height>3508</pwg:Height><pwg:Width>2480</pwg:Width><pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset></pwg:ScanRegion></pwg:ScanRegions>
</scan:ScanSettings>`);
  const result = await request(address('ScanJobs'), 'POST', xml, 'text/xml', 512 * 1024, 10000, signal);
  if (result.status !== 201 || !result.headers.location) throw new Error('Сканер не принял задание.');
  const job = new URL(result.headers.location, base);
  if (job.origin !== base.origin || job.username || job.password || job.search || job.hash
      || !job.pathname.startsWith(folder + '/ScanJobs/')) throw new Error('Сканер вернул неверный адрес задания.');
  const next = new URL(job.pathname.replace(/\/+$/, '') + '/NextDocument', base);
  const document = await request(next, 'GET', null, '', max, 35000, signal);
  if (document.status !== 200) throw new Error('Не удалось получить отсканированную страницу.');
  return { bytes: document.body, extension: pdf ? '.pdf' : '.jpg', label: 'Сканированная страница' };
}

function usbFiles(inventory) {
  try {
    const stat = lstatSync(inventory);
    if (!stat.isFile() || stat.uid !== 0 || stat.size > 256000) return [];
    const state = JSON.parse(readFileSync(inventory, 'utf8'));
    if (!Array.isArray(state.volumes)) return [];
    return state.volumes.slice(0, 6).filter(volume => /^[a-f0-9]{32}$/u.test(volume.id) && Array.isArray(volume.files))
      .map(volume => ({ id: volume.id, label: String(volume.label).slice(0, 60), total: volume.total,
        files: volume.files.slice(0, 80).filter(file => typeof file.name === 'string' &&
          file.name.length <= 180 && !/[\/\\\p{Cc}]/u.test(file.name) &&
          fileTypes.has(extname(file.name).toLowerCase()) && Number.isInteger(file.size) && file.size > 0 && file.size <= max),
      }));
  } catch { return []; }
}

async function usbRead(inventory, volumeId, name, signal) {
  const file = usbFiles(inventory).find(volume => volume.id === volumeId)?.files.find(row => row.name === name);
  if (!file) throw new Error('Файл недоступен на носителе.');
  const input = join(dirname(inventory), 'vol-' + volumeId, file.name);
  const fd = await open(input, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const stat = await fd.stat();
    if (!stat.isFile() || stat.size !== file.size || stat.size > max) throw new Error('Состояние файла изменилось.');
    return { bytes: await fd.readFile({ signal }), extension: extname(file.name).toLowerCase(), label: file.name };
  } finally { await fd.close(); }
}

module.exports = { printerInfo, printPDF, discoverPrinters, scan, usbFiles, usbRead, ippMessage, ippResponse };
