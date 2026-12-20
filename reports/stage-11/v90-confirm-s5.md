# S5: v90 confirmed (20.12.2026)

- После LAN-переарма v90 (candidate ba6f6744…) и перезагрузки:
  `anos.generation=ba6f6744…`, root sha cebb3a86…
- После PIN и chat-ready: `anos-slot-confirm` записал
  «Confirmed ANOS firmware ba6f6744…».
- `/opt/anos/bin/anos-update.py status`: active=ba6f6744… activeVersion=90
  candidate=null candidateVersion=null.
- `/run/anos-firmware/ANOS/slots` содержит только ba6f… (v89 слот удалён);
  candidate entry исчез; v90 root содержит update UI
  (index: update-summary; main: update:check) — проверено по root.
- Состояние vault (vpn/provider/wifi) унаследовано — state не входит в
  образ; повторный OTA-цикл v89→v90 подтверждён (rollback v90→v89 — отдельно).
