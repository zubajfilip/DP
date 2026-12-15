# Prvé spustenie s reálnou doskou (notebook v LAN)

Cieľ: doska XiaoZhi ESP32-S3 sa po prebudení pripojí na náš server na Macu a odpovie.

## 0. Účty a kľúče (variant D – Groq + Piper, predvolený)

1. Účet na https://console.groq.com → **API Keys** → vytvor kľúč (`gsk_...`).
2. V konzole Groq **Data Controls** zapni **Zero Data Retention** (dostupné všetkým zákazníkom podľa
   console.groq.com/docs/your-data; dôvod v `docs/decisions.md` D17).
3. Kľúč vlož do `server/.env` do `ROBO_ASR_API_KEY` aj `ROBO_LLM_API_KEY` (rovnaký kľúč).
4. Hlas Piper: `tools/download_models.sh` (stiahne `sk_SK-lili-medium` do `server/models/`)
   a `pip install -e ".[local]"`.
5. **Kontrola bez dosky:** `robo-check` – pošle otázku do LLM, odpoveď syntetizuje a prepis
   pošle späť do Whisperu. Pri každom kroku vypíše OK/CHYBA a čas. Ak LLM vráti prázdnu
   odpoveď, zvýš `ROBO_LLM_MAX_TOKENS` (gpt-oss premýšľa pred odpoveďou).

## 1. Server na Macu

```bash
brew install opus                      # systémová knižnica pre opuslib
cd ~/Desktop/DP/DP                     # lokálny klon repozitára
git fetch origin && git checkout main && git pull
cd server
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,local]"          # local = Piper (TTS); ".[gemini]" iba pre vývojové varianty
cp .env.example .env                   # predvolený variant D; doplň Groq kľúč (sekcia 0)
pytest -q                              # malo by prejsť všetko
robo-check                             # overí kľúče: LLM -> TTS -> ASR
robo-server                            # počúva na 0.0.0.0:8000
```

IP adresa Macu v sieti: `ipconfig getifaddr en0` (napr. `192.168.1.23`).
Kontrola z mobilu v tej istej Wi-Fi: `http://192.168.1.23:8000/health`.
Ak sa nedá pripojiť, povoľ prichádzajúce spojenia pre Python vo firewalle macOS.

Do `.env` nastav aj verejnú adresu WebSocketu, ktorú server pošle doske:

```
ROBO_PUBLIC_WS_URL=ws://192.168.1.23:8000/xiaozhi/v1/
```

(Ak ju nenastavíš, server ju odvodí z adresy, na ktorú sa doska pripojila – zvyčajne to tiež funguje.)

## 1b. Skúška vlastným hlasom bez dosky
Kým doska nie je pripravená, notebook môže hrať úlohu zariadenia (rovnaký protokol, Opus):

```bash
pip install sounddevice websockets
python tools/mic_client.py              # Enter = začni, Enter = koniec otázky
python tools/mic_client.py --mode auto  # koniec otázky určí VAD na serveri
```
Ak toto funguje, server a poskytovatelia sú v poriadku a prípadný problém s doskou
je v sieti alebo konfigurácii firmvéru.

## 2. Nasmerovanie dosky na server – bez prekompilovania firmvéru

Aktuálny firmvér xiaozhi-esp32 má v konfiguračnom portáli Wi-Fi pole **„Vlastná URL OTA“**
(zdroj: `main/boards/common/portal_settings.cc` a návod v `main/boards/m5stack/cardputer/README.md`
v repozitári 78/xiaozhi-esp32):

1. Vstup do nastavenia Wi-Fi: pri prvom štarte sa spustí sám, inak stlač **BOOT** počas úvodnej obrazovky.
2. Z mobilu sa pripoj na hotspot **`Xiaozhi-XXXX`** a otvor **http://192.168.4.1**.
3. Na karte **Advanced / Rozšírené** zadaj OTA URL: `http://192.168.1.23:8000/xiaozhi/ota/` a ulož.
   Presnú adresu (IP notebooku v LAN) vypíše server pri štarte: `Do poľa OTA vo Wi-Fi portáli zariadenia zadaj: ...`.
4. Zadaj domácu Wi-Fi a ulož. Doska sa reštartuje, zavolá náš OTA endpoint a uloží si adresu WebSocketu.

V logu servera by sa malo objaviť `OTA dotaz od <MAC> ...` a po prebudení `zariadenie pripojené`.

> **Pole OTA v portáli chýba?** Firmvér v2.4 (posledná hotová verzia napr. pre dosku
> Spotpear `sp-esp32-s3-1.28-box`) používa knižnicu esp-wifi-connect 3.2, ktorá pole
> „Custom OTA URL“ predvolene **skrýva** (`show_ota_config = false`), ale uloženie adresy cez
> endpoint `/advanced/submit` funguje ďalej (zdroj: `wifi_configuration_ap.cc` v 78/esp-wifi-connect
> v3.2.2; firmvér ju číta z NVS `wifi/ota_url`, `main/ota.cc`). Postup bez nahrávania firmvéru:
> 1. Mac pripoj na Wi-Fi `Xiaozhi-XXXX` (portál dosky).
> 2. V Termináli (IP Macu v **tvojej** sieti, nie v sieti dosky):
>    ```bash
>    curl -X POST http://192.168.4.1/advanced/submit -H 'Content-Type: application/json' \
>         -d '{"ota_url":"http://192.168.1.23:8000/xiaozhi/ota/"}'
>    ```
> 3. Potom v prehliadači na http://192.168.4.1 vyber domácu Wi-Fi a ulož ako zvyčajne.
>
> Až keby ani to nefungovalo, treba nahrať iný firmvér (webový flasher alebo `firmware/README.md`).

### Ktorú dosku mám?
Netreba to vedieť vopred: pri prvom `OTA dotaz` server vypíše `User-Agent` zariadenia v tvare
`<typ-dosky>/<verzia-firmvéru>` (napr. `bread-compact-wifi/2.5.4`; formát podľa `docs/ota.md`
v repozitári 78/xiaozhi-esp32). Typ dosky treba poznať iba pri vlastnom zostavení firmvéru
(prebúdzacie slovo „Ahoj Mimi“, `docs/wake-word.md`).

### Prebúdzacie slovo „Ahoj Mimi“
Po prvom úspešnom rozhovore (s predvoleným slovom alebo tlačidlom) sa dá vymeniť prebúdzacie
slovo bez kompilácie firmvéru – postup „Fáza 1“ v `docs/wake-word.md` (balík dát s MultiNet,
server ho pošle cez MCP, potom reštart dosky).

### Displej a diakritika
Text na displeji (prepis, titulky) kreslí font zariadenia. Ak niektoré písmená s diakritikou
chýbajú, firmvér pozná rozšírenie `glyph_push`, cez ktoré server môže chýbajúce znaky poslať
(`docs/glyph-push.md` vo firmvéri). Náš server ho zatiaľ neimplementuje (TODO) – hlas to neovplyvní.

## 3. Prvý rozhovor

- Prebuď dosku (wake word alebo tlačidlo) a povedz otázku.
- Na displeji sa má zobraziť prepis (správa `stt`) a potom zaznie odpoveď.
- Časy jednotlivých krokov: `server/logs/turns.jsonl` (stĺpec `first_audio_ms` = latencia).

## 4. Keď niečo nejde

| príznak | čo skontrolovať |
|---|---|
| doska ukazuje chybu pripojenia | IP/port v OTA URL, firewall, či doska a Mac sú v tej istej sieti |
| v logu nie je `OTA dotaz` | OTA URL v portáli (musí končiť `/xiaozhi/ota/`) |
| pripojí sa, ale nič nepočuť | `ROBO_TTS_PROVIDER` a kľúče; s `fake` zaznie iba tón |
| odpoveď sa nespustí po otázke | režim `auto`: zvýš/zníž `ROBO_VAD_ENERGY_THRESHOLD`, prípadne `ROBO_VAD_PROVIDER=silero` |
| odpoveď je useknutá | `ROBO_TTS_SAMPLE_RATE=16000` (niektoré dosky) |

## 5. Kontrolný zoznam pre prvé testovanie s doskou
Všetko nižšie je pokryté testami so simulovaným zariadením, ale **na reálnej doske ešte nebolo
overené**. Odporúčané poradie (každý krok stavia na predošlom):

| # | čo skúsiť | čo má byť v logu servera / na doske | súvisí s |
|---|---|---|---|
| 1 | zapnúť dosku po nastavení OTA URL | `OTA dotaz od <MAC>`, potom po prebudení `zariadenie pripojené` a `hello od zariadenia … protokol v1` | OTA, D1, D4 |
| 2 | prebudiť a položiť otázku (`fake` poskytovatelia) | na displeji prepis, zaznie tón; `logs/turns.jsonl` má nový riadok | protokol |
| 3 | to isté s reálnymi poskytovateľmi (variant D alebo A) | odpoveď po slovensky, `first_audio_ms` v `turns.jsonl` | H1 |
| 4 | prebudenie frázou | `wake word: <text>` a riadok v `logs/events.jsonl` | H3 |
| 5 | po pripojení počkať 2 s | `MCP nástroje zariadenia: self.audio_speaker.set_volume, …` | D11 |
| 6 | povedať „hlasnejšie“ / „potichu“ / „hlasitosť na 40“ | hlasitosť sa zmení, odpoveď „Dobre, budem hovoriť …“ | D11 |
| 7 | povedať iba „ehm“ | „Prepáč, to mi ušlo. Povieš to ešte raz?“, LLM sa nevolá | `intents.py` |
| 8 | prerušiť odpoveď tlačidlom | `abort (…)`, odpoveď stíchne | protokol |
| 9 | doska s AEC (režim `realtime`): skočiť do reči počas odpovede | `barge-in: dieťa hovorí počas odpovede, prerušujem` | D10 |
| 10 | dva rozhovory za sebou do 5 min („Ako sa volá mačka?“ → „A čo je?“) | druhá odpoveď nadväzuje na prvú | D12 |
| 11 | hodinu nechať bežať rádio/rozprávku | počet `wake` v `events.jsonl` = falošné prebudenia (`tools/wakeword/far_frr.py far`) | H3 |

Pri každom probléme pomôže výstup servera v termináli a posledný riadok `turns.jsonl`
(pole `error`, `extra`).
