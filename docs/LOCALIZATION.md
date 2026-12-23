# Interface language

Since v95 the ANOS kiosk language is a system-wide setting. English is the
default. Russian is shipped in `apps/ai-shell/locales/ru.json`.

- The selected language is stored on the firmware carrier in
  `/run/anos-firmware/ANOS/language.json`; it survives A/B updates and is
  available to the PIN gate before the vault is unlocked.
- The vault control socket (`anos-vault.py`) serves `language` and
  `set-language`. The main process exposes `i18n:get` / `i18n:set`; the
  renderer loads the locale at startup, translates static and dynamically
  assigned text, and reloads after a language change.
- The selector is the "Interface language" field in the setup screen.

## Adding a language

1. Copy `apps/ai-shell/locales/en.json` to `<code>.json` (e.g. `de.json`) and
   translate all values; keep keys unchanged. Add `name` as the native language
   name.
2. Add the PIN-gate English→Russian pairs as in `ru.json` (keys such as
   `Session Vault`, `Enter your PIN to open AI Shell.`) for the new language
   as well. The canonical kiosk source strings are Russian; English (and
   Russian) have dictionaries because the PIN gate was rewritten in English.
3. Add the locale file to the image build (`recovery/build-v95.sh` /
   `lab/ci/build-v92-ci.sh`) and release it through the normal gate.
4. No code changes are required in the language selector: it lists every
   `locales/*.json` file present in the image.
