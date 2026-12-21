# v91 — lab SSH убран из образа, OTA через anos-updates (21.12.2026)

- build-v91 = v90 + удаление `/etc/anos-ssh` (sshd_config, host_ed25519,
  authorized_keys), `/etc/systemd/system/anos-lab-sshd.service` и symlink
  в multi-user.target.wants.  Пакет openssh-server остаётся, но ssh.service
  замаскирован (как с v53), sshd больше не стартует.
- setup.cjs: sshAddress снова только при наличии
  `/etc/anos-ssh/sshd_config` — строка SSH в интерфейсе скрыта.
- v91 generation 12e7e087…, root 082617a1…; ассеты GitHub release
  `anos-updates` заменены на v91 (manifest 200), т.е. обычный OTA.
- Установка на S5 ожидает PIN/сети: `anos-update check` → v91 → install →
  reboot → PIN → confirm.
