'use strict';

const { closeSync, fsyncSync, openSync, readFileSync, renameSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

function readVaultState(directory, name, fallback) {
  if (!directory) return fallback;
  try {
    return JSON.parse(readFileSync(join(directory, name), 'utf8'));
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    return fallback;
  }
}

function writeVaultState(directory, name, value) {
  if (!directory) return;
  const target = join(directory, name);
  const pending = target + '.tmp';
  const file = openSync(pending, 'w', 0o600);
  try {
    writeFileSync(file, JSON.stringify(value));
    fsyncSync(file);
  } finally {
    closeSync(file);
  }
  renameSync(pending, target);
  const dir = openSync(directory, 'r');
  try {
    fsyncSync(dir);
  } finally {
    closeSync(dir);
  }
}

module.exports = { readVaultState, writeVaultState };
