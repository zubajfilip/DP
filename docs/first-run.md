# Prvé spustenie s reálnou doskou (notebook v LAN)

Cieľ: doska XiaoZhi ESP32-S3 sa po prebudení pripojí na náš server na Macu a odpovie.

## 1. Server na Macu

```bash
brew install opus                      # systémová knižnica pre opuslib
cd ~/Desktop/DP/DP                     # lokálny klon repozitára
git fetch origin && git checkout claude/project-thread-ms4i3g   # (alebo main po zlúčení PR)
cd server
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,gemini]"         # + ".[local]" pre Piper / faster-whisper / Silero
cp .env.example .env                   # vyplň variant (bez kľúčov: ROBO_*_PROVIDER=fake)
pytest -q                              # malo by prejsť všetko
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

> Ak má doska starší firmvér bez tohto poľa, treba nahrať novší – buď hotový binárny súbor podľa
> „Beginner's Firmware Flashing Guide“ (odkaz v README firmvéru), alebo zostaviť podľa `firmware/README.md`.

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
