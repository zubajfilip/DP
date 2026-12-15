# Firmvér zariadenia (XiaoZhi ESP32-S3)

Používame open-source firmvér https://github.com/78/xiaozhi-esp32 (licencia MIT).
Vlastný firmvér zatiaľ nepíšeme – server implementuje jeho protokol.

## Nasmerovanie na náš server

**Najjednoduchšie bez prekompilovania:** konfiguračný portál Wi-Fi má pole „Vlastná URL OTA“ –
postup je v [docs/first-run.md](../docs/first-run.md).

Alternatívne pri vlastnom zostavení: firmvér po štarte volá **OTA URL** (`CONFIG_OTA_URL`, v menuconfig „Default OTA URL“).
Predvolená hodnota je `https://api.tenclass.net/xiaozhi/ota/` (cloud výrobcu) – treba ju
zmeniť na náš server, napr. `http://192.168.1.10:8000/xiaozhi/ota/`.
Náš endpoint vráti adresu WebSocketu (`/xiaozhi/v1/`) a token.

Postup (ESP-IDF podľa README firmvéru):

```bash
git clone https://github.com/78/xiaozhi-esp32 && cd xiaozhi-esp32
# firmvér vyžaduje ESP-IDF v6.0.1+ (odporúčaná vetva release/v6.1, podľa README firmvéru)
idf.py set-target esp32s3
idf.py menuconfig
#  Xiaozhi Assistant → Default OTA URL       = http://<IP servera>:8000/xiaozhi/ota/
#  Xiaozhi Assistant → Default Language      = Slovak
#  Xiaozhi Assistant → Board Type            = <naša doska – TREBA OVERIŤ presný typ>
#  Xiaozhi Assistant → Wake Word Implementation Type = Multinet model (Custom Wake Word)
#  Xiaozhi Assistant → Custom Wake Word = ahoy mimi ; Display = Ahoj Mimi ; Threshold = 15–20
idf.py build flash monitor
```

> TODO (Filip): zistiť presný model dosky (výrobca, displej 1,28" GC9A01?) a zodpovedajúci
> `BOARD_TYPE_*`. V Kconfig je napr. `BOARD_TYPE_SPOTPEAR_ESP32_S3_1_28_BOX` a displej
> `LCD_GC9A01_240X240`.

## Dôležité voľby

| voľba | odporúčanie | prečo |
|---|---|---|
| `CONFIG_OTA_URL` | náš server | inak dáta idú do cloudu výrobcu |
| `CONFIG_LANGUAGE_SK_SK` | áno | slovenské systémové hlášky |
| `CONFIG_SEND_WAKE_WORD_DATA` | zvážiť `n` | inak sa posiela audio prebúdzacieho slova na server |
| `CONFIG_USE_AFE_WAKE_WORD` | áno (ESP32-S3 + PSRAM) | WakeNet s AEC/NS |
| `CONFIG_USE_CUSTOM_WAKE_WORD` | pre „Ahoj Mimi“ | MultiNet „custom wake word“ – anglický prepis (`ahoy mimi`) alebo pinyin; varianty a prah pozri [docs/wake-word.md](../docs/wake-word.md) |

## Wake word (H3)

Firmvér používa ESP-SR WakeNet (hotové modely, napr. „Hi ESP“) alebo MultiNet s vlastnou
frázou. Plán pre „Ahoj Mimi“ (fáza 1 bez tréningu, fáza 2 vlastný model) je v
[docs/wake-word.md](../docs/wake-word.md).

Pri zostavení cez `scripts/build.py` sa jedna vlastná fráza berie z `CONFIG_CUSTOM_WAKE_WORD`
a zapíše do `index.json` v balíku assets (`multinet_model`). Viac variantov naraz (tolerancia
voči skomoleniu) treba doplniť priamo do zoznamu `commands` v `index.json` – firmvér načíta
všetky položky s akciou `wake`.

## Bezpečnosť pri fyzickom prístupe (pre sériové zariadenie, nie prototyp)
Firmvér ukladá heslo Wi-Fi aj `websocket.url`/`token` do NVS (`main/ota.cc`, `Settings("websocket")`)
nešifrovane. Pre výrobu: Flash Encryption + NVS Encryption + Secure Boot v2 a vypnutý UART download
mode (ESP-IDF dokumentácia pre ESP32-S3). Zapisuje sa do eFuse – **nevratné**, preto ho na vývojovej
doske nezapíname.
