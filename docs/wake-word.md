# Vlastné prebúdzacie slovo („Ahoj Mimi“)

Filipova požiadavka: vlastná fráza, ľahká na výslovnosť pre dieťa, ktorá funguje
aj keď dieťa mrmlá, ráčkuje alebo frázu skomolí.

## Voľba frázy
„Ahoj Mimi“ je dobrá voľba aj z logopedického hľadiska:
- obsahuje iba samohlásky a hlásky M, J, H, ktoré deti osvojujú najskôr
  (samohlásky a perné spoluhlásky B, P, M už v 12–18 mesiacoch),
- neobsahuje R, L ani sykavky (S, C, Z, Š, Č, Ž), ktoré sa osvojujú najneskôr (3–4 roky)
  a sigmatizmus a rotacizmus sú najčastejšie druhy dyslálie; nesprávna výslovnosť je
  fyziologická do 5 rokov.
  Zdroj: Ľ. Hollá, *Prevencia porúch reči u detí v MŠ*, MPC Bratislava, 2015,
  ISBN 978-80-565-1408-5, s. 7, 10 a príloha 2.
  https://archiv.mpc-edu.sk/sites/default/files/publikacie/holla_prevencia_poruch_reci.pdf
- dve slová a 4 slabiky; dokumentácia ESP-SR uvádza, že prebúdzacie slovo má zvyčajne
  3–6 symbolov (slabík), takže dĺžka zodpovedá bežnej praxi.

## Čo vie firmvér XiaoZhi (overené v zdrojovom kóde, `main/Kconfig.projbuild`)
| Typ | Konfigurácia | Slovenčina? |
|---|---|---|
| WakeNet + AFE (`USE_AFE_WAKE_WORD`) | predtrénované slová Espressif (napr. „Hi ESP“, „Nǐ hǎo Xiǎozhì“) | vlastné slovo len cez platený tréning Espressif (jednorazový poplatok, ≥ 20 000 nahrávok od 500 ľudí, z toho ≥ 100 detí, alebo iba TTS vzorky) |
| MultiNet „Custom Wake Word“ (`USE_CUSTOM_WAKE_WORD`) | ľubovoľná fráza zapísaná anglicky alebo pinyinom, bez tréningu | MultiNet podporuje iba angličtinu a čínštinu → slovenskú frázu treba **prepísať anglickým pravopisom** |

Zdroje: ESP-SR dokumentácia, Command Word
(https://docs.espressif.com/projects/esp-sr/en/latest/esp32s3/speech_command_recognition/README.html)
a Wake Word Customization
(https://docs.espressif.com/projects/esp-sr/en/latest/esp32s3/wake_word_engine/ESP_Wake_Words_Customization.html).

## Odporúčaný postup

### Fáza 1 – hneď, bez tréningu: MultiNet s viacerými variantmi
`CustomWakeWord` vo firmvéri načíta z balíka assets (`index.json`) **zoznam** príkazov,
každý s akciou `wake` (`main/audio/wake_words/custom_wake_word.cc`, `ParseWakenetModelConfig`).
Tolerancia voči skomoleniu sa teda dá dosiahnuť tak, že pridáme viac anglických prepisov
toho istého a znížime prah:

```json
"multinet_model": {
  "language": "en",
  "threshold": 0.15,
  "duration": 3000,
  "commands": [
    {"command": "ahoy mimi",    "text": "Ahoj Mimi", "action": "wake"},
    {"command": "a hoy mimi",   "text": "Ahoj Mimi", "action": "wake"},
    {"command": "ahoy meemee",  "text": "Ahoj Mimi", "action": "wake"},
    {"command": "hoy mimi",     "text": "Ahoj Mimi", "action": "wake"},
    {"command": "ahoy mimmy",   "text": "Ahoj Mimi", "action": "wake"}
  ]
}
```
- „ahoy“ je anglické slovo s výslovnosťou blízkou slovenskému „ahoj“.
- Prepisy, prah aj `duration` sú **návrh na otestovanie**, nie overené hodnoty.
- Nižší prah = citlivejšie (menej odmietnutí dieťaťa, viac falošných aktivácií).
- **Firmvér v2.6 netreba kompilovať** (overené v zdrojovom kóde 12/2026): typ detektora sa volí
  pri štarte podľa modelov v oddiele `assets` – ak je tam MultiNet, použije sa namiesto WakeNet
  (`main/audio/engines/afe_audio_engine.cc`). Stačí teda vymeniť balík dát.

#### Postup fázy 1 (bez kábla, cez náš server)
1. Typ dosky a verziu firmvéru vypíše server pri prvom `OTA dotaz` (User-Agent `<doska>/<verzia>`).
2. Stiahni zip tej istej dosky a verzie z https://github.com/78/xiaozhi-esp32/releases
   (napr. `v2.6.0_bread-compact-wifi.zip`) – z neho sa vezme pôvodný font a ostatné dáta.
3. Modely ESP-SR (iba anglický MultiNet7):
   ```bash
   git clone --depth 1 --filter=blob:none --sparse https://github.com/espressif/esp-sr
   git -C esp-sr sparse-checkout set model/multinet_model/mn7_en
   ```
4. Balík:
   ```bash
   python tools/wakeword/make_multinet_assets.py --base v2.6.0_<doska>.zip --esp-sr esp-sr \
       --out server/assets/assets_mimi.bin
   ```
   Predvolené frázy: `ahoy mimi`, `ahoy meemee` (prebudenie) a návnady `ahoy mommy`, `ahoy mama`
   s akciou `none` – MultiNet vyberá najpodobnejší príkaz, takže „Ahoj mami“ by mala vyhrať
   návnada (treba zmerať). Prah 0,2 = predvolená hodnota firmvéru.
5. V `server/.env`: `ROBO_ASSETS_PUSH=assets_mimi.bin`, reštart servera. Po pripojení zariadenia
   server cez MCP zavolá `self.assets.set_download_url` (raz pre každé zariadenie, záznam
   v `data/assets_pushed.json`) a v logu napíše, že treba dosku reštartovať.
6. Dosku vypni a zapni: na displeji sa ukáže sťahovanie, potom má reagovať na „Ahoj Mimi“.
   Server zapíše prebudenie do `logs/events.jsonl` s textom „Ahoj Mimi“.

**Návrat k pôvodnému slovu:** `make_multinet_assets.py --base <zip> --original --out server/assets/assets_orig.bin`
a `ROBO_ASSETS_PUSH=assets_orig.bin` (nový názov = server ho pošle znova), potom reštart dosky.
**Bez servera (káblom):** `esptool.py --chip esp32s3 write_flash <adresa> assets_mimi.bin` –
adresu oddielu `assets` skript vypíše (pri v2.6 `0x800000`).

Licencia: modely ESP-SR sú pod licenciou Espressif (iba pre čipy Espressif), preto ich
do repozitára necommitujeme – balík vzniká lokálne (`server/assets/` je v `.gitignore`).

### Pozor: „Ahoj mami“
„Mimi“ a „mami“ sa líšia jednou samohláskou a dieťa „Ahoj mami“ hovorí doma každý deň.
To je najpravdepodobnejší zdroj falošných aktivácií. Preto:
- vo fáze 1 overiť, či MultiNet s nízkym prahom nereaguje na „Ahoj mami“ (pri FAR merať zvlášť),
- vo fáze 2 pridať do tréningu ťažké negatívy – `generate_samples.py --negatives`
  (`HARD_NEGATIVES`: mami, mama, Mimo, Miro, Miki, Mini, …), rovnako ako openWakeWord pridáva
  foneticky podobné frázy (napr. „hey jealous“ pri „hey jarvis“, `docs/models/hey_jarvis.md`),
- ak by to nestačilo, zvážiť meno s inou samohláskou aj spoluhláskou (napr. trojslabičné meno)
  – rozhodnutie pre Filipa.

### Fáza 2 – vlastný model (cieľ DP, H3)
Natrénovať malý model (microWakeWord / Edge Impulse 1D CNN podľa plánu DP2) na:
1. syntetických vzorkách z TTS – `tools/wakeword/generate_samples.py` (varianty frázy
   vrátane skomolenín × viac hlasov × posun tónu/tempa smerom k detskému hlasu),
2. skutočných nahrávkach detí (so súhlasom rodičov), ktoré zároveň tvoria testovaciu sadu
   pre FAR/FRR – testovať treba **iba na skutočných nahrávkach**, nie na syntetických.
Konkrétny postup s microWakeWord (github.com/kahrendt/microWakeWord, Apache-2.0, notebook
`notebooks/basic_training_notebook.ipynb`):
- pozitíva: priečinok WAV 16 kHz z `generate_samples.py` namiesto anglického piper-sample-generator
  (ten má iba anglický model `en_US-libritts_r-medium`),
- augmentácia: `microwakeword.audio.augmentation.Augmentation` (šum, ozvena RIR, posun tónu),
- negatíva: predpočítané spektrogramy z Hugging Face `kahrendt/microwakeword` (reč, ticho,
  „dinner party“) + naše ťažké negatívy; **pozor, licencie týchto dát sú zmiešané a autor ich
  označuje ako vhodné iba na nekomerčné použitie** – pre DP v poriadku, pre produkt nie,
- validácia/test: autor upozorňuje, že testovanie na vzorkách z toho istého TTS nadhodnocuje
  výsledok – test iba na skutočných nahrávkach alebo inom TTS,
- výstup: kvantizovaný streaming `.tflite` pre TensorFlow Lite Micro (ESPHome ho na ESP32-S3
  používa cez komponent `micro_wake_word`).
Tréning na CPU je pomalý; autor odporúča GPU (Colab s GPU alebo lokálne).

Model sa potom integruje do firmvéru ako nová implementácia rozhrania `WakeWord`
(rovnaké rozhranie ako `CustomWakeWord`/`AfeWakeWord`) – to je jediná nutná zmena firmvéru.

### Voliteľne – dvojstupňové overenie
Komerčné asistenty používajú tolerantnú detekciu na zariadení a overenie v cloude, ktoré
odfiltruje falošné aktivácie (Amazon AVS: *Cloud-Based Wake Word Verification*,
https://developer.amazon.com/docs/alexa-voice-service/enable-cloud-based-wake-word-verification.html).
Firmvér XiaoZhi pri `CONFIG_SEND_WAKE_WORD_DATA` posiela audio prebúdzacieho slova serveru,
takže server by mohol aktiváciu overiť. Dnes ho zámerne zahadzujeme (minimalizácia dát) –
zapnúť iba ak bude FAR pri tolerantnom prahu neprijateľná, a zvážiť dopad na súkromie.

## Meranie (H3)
FRR = podiel nahrávok s frázou, na ktoré sa zariadenie nezobudilo (detské nahrávky, rôzna
vzdialenosť, hluk). FAR = počet falošných aktivácií za hodinu bežného zvuku v domácnosti
(rozprávka, rozhovor, TV). Pre každú fázu zmerať rovnako.

Zber výsledkov bez zásahu do firmvéru: server pri každom prebudení (`listen state=detect`)
zapíše do `server/logs/events.jsonl` iba čas a text frázy (bez zvuku). Vyhodnotenie:

```bash
# FAR: hodinu púšťame negatívnu nahrávku (rozprávka, rozhovor, TV)
python tools/wakeword/far_frr.py far --start 10:00 --end 11:00
# FRR: v okne 12:00–12:20 dieťa (alebo nahrávka) povie frázu 50-krát
python tools/wakeword/far_frr.py frr --start 12:00 --end 12:20 --played 50
```
Prebudenia bližšie ako 2 s sa rátajú ako jedno (`--merge-s`).
