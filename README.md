# DP – Hlasový spoločník pre deti (ESP32-S3)

Kód k diplomovej práci **Návrh inteligentného zariadenia pre deti s podporou hlasovej
komunikácie** (Bc. Filip Zubaj, FIIT STU, vedúci Ing. Richard Marko, PhD.).

Zariadenie je doska **XiaoZhi ESP32-S3** s open-source firmvérom
[xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (MIT). Tento repozitár obsahuje
vlastnú **serverovú časť**, ktorá hovorí protokolom tohto firmvéru, takže firmvér
nie je nutné prepisovať, stačí ho nasmerovať na náš server.

```
 ESP32-S3 (XiaoZhi FW)                         Robo server (Python, FastAPI)
 ┌─────────────────────┐   POST /xiaozhi/ota/   ┌──────────────────────────────────────┐
 │ wake word (ESP-SR)  │ ─────────────────────▶ │ OTA: vráti URL WebSocketu + token     │
 │ mikrofón → Opus     │   WS /xiaozhi/v1/      │                                      │
 │ reproduktor ← Opus  │ ◀────────────────────▶ │ Opus→PCM → VAD → ASR → LLM → vety →   │
 │ displej (emócie)    │  JSON + binárny Opus   │ TTS → PCM→Opus (stream, po vetách)    │
 └─────────────────────┘                        └──────────────────────────────────────┘
```

## Štruktúra

| cesta | obsah |
|---|---|
| `server/robo_server/protocol/` | správy WebSocket protokolu XiaoZhi (hello, listen, stt, tts, binárne v1–v3) |
| `server/robo_server/audio/` | Opus kodek, WAV, prevzorkovanie, energetický VAD |
| `server/robo_server/pipeline/` | poskytovatelia ASR / LLM / TTS a delenie odpovede na vety |
| `server/robo_server/prompts/` | systémový prompt (z kapitoly Návrh) |
| `server/robo_server/session.py` | stavový automat jedného zariadenia (jedna konverzačná otočka) |
| `server/robo_server/main.py` | FastAPI aplikácia (`/xiaozhi/ota/`, `/xiaozhi/v1/`, `/health`) |
| `server/robo_server/metrics.py` | časy krokov každej otočky → `logs/turns.jsonl` (H1) |
| `tools/fake_device.py` | simulátor zariadenia: pošle WAV, zmeria latenciu |
| `tools/safety_eval/` | 100 testovacích promptov + vyhodnotenie (H2) |
| `firmware/` | ako zostaviť a nasmerovať firmvér XiaoZhi na náš server |
| `docs/` | architektúra, poskytovatelia a ich ceny, rozhodnutia |
| `TODO.md` | čo ešte treba spraviť + otvorené otázky |

## Rýchly štart

```bash
cd server
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # + ".[local]" pre faster-whisper a Piper
# macOS: brew install opus   (opuslib potrebuje systémovú knižnicu libopus)
cp .env.example .env               # vyber variant A/B/C a doplň kľúče
robo-server                        # počúva na 0.0.0.0:8000

# test bez zariadenia (iný terminál):
python ../tools/fake_device.py --mode manual otazka.wav
```

Bez akýchkoľvek kľúčov sa dá všetko vyskúšať s `ROBO_*_PROVIDER=fake`.

**Pripojenie reálnej dosky:** [docs/first-run.md](docs/first-run.md) – OTA URL sa dá nastaviť
v konfiguračnom portáli Wi-Fi dosky, firmvér netreba prekompilovať.

**Rodičovská stránka:** `http://<server>:8000/rodic` (vyžaduje `ROBO_ADMIN_TOKEN`).

Testy: `cd server && pytest`

## Poskytovatelia

Každý krok sa dá prepnúť v `.env` – podrobnosti a ceny v [docs/providers.md](docs/providers.md).

| krok | podľa DP | bezplatná náhrada na testovanie |
|---|---|---|
| ASR | OpenAI `whisper-1` | Groq `whisper-large-v3-turbo` (free tier), lokálne faster-whisper |
| LLM | OpenAI `gpt-4o` | Gemini (free tier, OpenAI-kompatibilné API), Groq, lokálne Ollama |
| TTS | ElevenLabs Multilingual v2 | lokálne Piper `sk_SK-lili-medium`, OpenAI TTS |
