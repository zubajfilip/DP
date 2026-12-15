# Nasadenie mimo notebooku (neskôr)

> **Neotestované** – v prostredí, kde vznikol kód, nebol Docker. Pred použitím overiť.

Cieľ: server na VPS v EÚ, zariadenie sa pripája cez `wss://` (šifrovane, NFR-04).

1. VPS s Dockerom a doménou (A záznam na IP servera), napr. `robo.example.sk`.
2. `git clone` repozitára, `cp server/.env.example server/.env`, vyplniť kľúče a
   **`ROBO_DEVICE_TOKEN`** (náhodný reťazec – bez neho by sa na WebSocket mohol pripojiť ktokoľvek)
   a **`ROBO_ADMIN_TOKEN`** pre rodičovskú stránku.
3. `cd deploy && ROBO_DOMAIN=robo.example.sk docker compose up -d --build`
4. Kontrola: `https://robo.example.sk/health`.
5. Na doske zmeniť OTA URL vo Wi-Fi portáli na `https://robo.example.sk/xiaozhi/ota/`.
   OTA odpoveď vráti `wss://robo.example.sk/xiaozhi/v1/` a token (pozri `docs/first-run.md`).

Caddy vybaví certifikát Let's Encrypt automaticky a WebSocket preposiela bez ďalšej konfigurácie
(https://caddyserver.com/docs/automatic-https, https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Čo zostáva otvorené:
- zálohovanie `robo-data` (SQLite s profilmi a štatistikou tém – bez obsahu rozhovorov),
- logy `robo-logs/turns.jsonl` obsahujú iba časy a dĺžky, nie text,
- obmedzenie prístupu na `/rodic` (admin token je jediná ochrana).
