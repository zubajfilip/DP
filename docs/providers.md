# Poskytovatelia ASR / LLM / TTS

Server volá ASR a LLM cez **OpenAI-kompatibilné API** (`openai` Python SDK s vlastným
`base_url`). Vďaka tomu sa poskytovateľ mení iba v `.env`, bez zmeny kódu.

Údaje nižšie som overoval 15. 12. 2026 z oficiálnej dokumentácie. Ceny a limity sa menia,
preto ich pred citovaním v práci over znova a uveď dátum prístupu.

## ASR

| poskytovateľ | model | poznámka | zdroj |
|---|---|---|---|
| OpenAI | `whisper-1` | podľa návrhu v DP | https://developers.openai.com/api/docs/guides/speech-to-text |
| Groq | `whisper-large-v3`, `whisper-large-v3-turbo` | OpenAI-kompatibilný endpoint `https://api.groq.com/openai/v1`; free plán: 10 req/min, 100 req/deň, 7 200 s audia/deň; platené 0,111 $/h (v3), 0,04 $/h (turbo); min. účtovaná dĺžka 10 s | https://console.groq.com/docs/speech-to-text, https://console.groq.com/docs/rate-limits |
| lokálne | faster-whisper (`large-v3-turbo`, int8) | zadarmo, beží na CPU/GPU notebooku; vhodné ako baseline a pre úplne offline variant | https://github.com/SYSTRAN/faster-whisper |

**Poznámka k ochrane súkromia:** pri Groq a lokálnom Whisperi ide o rovnaký model Whisper
large-v3 (Radford et al.), takže výsledky WER by mali byť porovnateľné so zdrojmi v kap. 2.
Pri Groq treba v práci riešiť, kde sa dáta spracúvajú (GDPR, NFR-04) – to som zatiaľ
neoveroval.

## LLM

| poskytovateľ | `ROBO_LLM_BASE_URL` | poznámka | zdroj |
|---|---|---|---|
| OpenAI | (prázdne) | `gpt-4o` podľa DP | – |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` | OpenAI-kompatibilné rozhranie podporuje streaming; free tier existuje, presné limity sú v AI Studio | https://ai.google.dev/gemini-api/docs/openai, https://ai.google.dev/gemini-api/docs/rate-limits |
| Groq | `https://api.groq.com/openai/v1` | free plán napr. `openai/gpt-oss-120b`, `openai/gpt-oss-20b` (10 req/min, 100 req/deň) | https://console.groq.com/docs/rate-limits |
| Ollama (lokálne) | `http://localhost:11434/v1` | zadarmo, offline; kvalita slovenčiny malých modelov je otázna – treba otestovať | https://ollama.com |

## TTS

| poskytovateľ | poznámka |
|---|---|
| ElevenLabs | endpoint `POST /v1/text-to-speech/{voice_id}/stream`, žiadame `output_format=pcm_24000` (surové PCM, žiadne MP3 → netreba dekóder na serveri). Parameter `language_code` podľa SDK nie je podporovaný pre `multilingual_v2`, preto ho posielame iba pre iné modely. |
| OpenAI TTS | `response_format="pcm"` (24 kHz, 16 bit, mono). |
| Piper (lokálne) | slovenský hlas `sk_SK-lili-medium` (22 050 Hz, 1 hovoriaca, dataset CC0 podľa MODEL_CARD). Model: https://huggingface.co/rhasspy/piper-voices/tree/main/sk/sk_SK/lili/medium. Je to dospelý ženský hlas – na testovanie OK, pre deti asi nie ideál. |

## Gemini – všetko jedným kľúčom

> **Pozor (D17):** aktuálne podmienky Gemini API (účinné od 23. 3. 2026) zakazujú použitie v službe
> určenej pre osoby mladšie ako 18 rokov alebo nimi pravdepodobne používanej. Gemini teda iba na vývoj.

Podľa dokumentácie Gemini API (navštívené 15. 12. 2026):
- **TTS** („Speech generation“): modely `gemini-3.8-flash-tts` a `gemini-3.8-flash-lite-tts` majú
  slovenčinu v zozname; volajú sa cez rozhranie Interactions, unárne volanie vracia WAV, streamované
  surové PCM 16-bit, mono, 24 kHz (vyžiadať sa dá aj `audio/l16`). Štýl reči sa zadáva ako
  anotácia `speech_metadata` („pokojne a priateľsky…“). 30 hotových hlasov (napr. Kore, Puck, Leda).
  https://ai.google.dev/gemini-api/docs/speech-generation
- **Prepis reči** („Audio transcription“): špecializovaný model `gemini-3.5-transcribe` cez
  Interactions, `transcription_config.language_codes=["sk-SK"]`, `custom_vocabulary` (do 1000 slov).
  https://ai.google.dev/gemini-api/docs/generate-content/transcribe
- **LLM** cez OpenAI-kompatibilné rozhranie (pozri vyššie).

Implementácia: `server/robo_server/pipeline/gemini.py` (balík `google-genai`, `pip install -e ".[gemini]"`).
Názvy modelov sú v `.env` – Google ich často mení, aktuálne over v AI Studio. Modely 2.5 sú
podľa AI Studio dostupné iba účtom, ktoré ich už používali (D15).
**Zatiaľ netestované s reálnym kľúčom** (test iba proti schéme SDK).

**Ochrana údajov (dôležité pre kapitolu o súkromí).** Podľa Gemini API Additional Terms of Service
(verzia z 7. 10. 2025, https://ai.google.dev/gemini-api/terms-archive/terms_10_07_25):
- pri *Unpaid Services* Google používa vstupy a výstupy na zlepšovanie produktov a môžu ich čítať
  ľudskí hodnotitelia („Do not submit sensitive, confidential, or personal information…“),
- pri *Paid Services* ich na zlepšovanie nepoužíva, iba ich krátko loguje kvôli zneužitiu,
- **pre používateľov v EHP, Švajčiarsku a UK sa podmienky Paid Services uplatňujú aj na bezplatnú kvótu.**
- API smie používať iba osoba staršia ako 18 rokov – prevádzkovateľom je rodič/vývojár, nie dieťa.

Aktuálne znenie podmienok (https://ai.google.dev/gemini-api/terms) som nevedel načítať – pred citovaním
v práci ho over.

## Prečo nie Kokoro
Kokoro-82M (Apache-2.0) je kvalitný a malý TTS model, ale podporuje iba angličtinu, japončinu,
čínštinu, španielčinu, francúzštinu, hindčinu, taliančinu a portugalčinu – nie slovenčinu
(https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md).

## Odporúčanie na začiatok

Na vývoj a testovanie: **variant G (všetko Gemini)** ak bude študentský kľúč, inak
**Groq ASR + Gemini LLM + Piper TTS** (variant B) – všetko zadarmo. **Pozor:** Gemini iba vtedy,
keď s prototypom hovorí dospelý (D17). Bezplatná možnosť bez Gemini je **variant D** (Groq ASR +
Groq LLM `openai/gpt-oss-120b` + Piper, so Zero Data Retention) – slovenčinu LLM treba overiť. ElevenLabs a GPT-4o zapnúť až na merania, ktoré pôjdu do práce,
aby výsledky zodpovedali navrhnutej architektúre (alebo upraviť návrh v práci).

## Poznámka (15. 12. 2026): nový OpenAI model prepisu
OpenAI dokumentácia (Speech to text) uvádza ako odporúčaný model `gpt-transcribe` (podporuje
`prompt`, `keywords`, `languages`); `whisper-1` „poskytuje menej kontroly“. Keďže ide o
OpenAI-kompatibilné API, dá sa vyskúšať iba zmenou `ROBO_ASR_MODEL` – cenu a podporu slovenčiny
treba overiť pred použitím.
