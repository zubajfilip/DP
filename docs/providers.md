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

## Odporúčanie na začiatok

Na vývoj a testovanie: **Groq ASR + Gemini LLM + Piper TTS** (variant B v `.env.example`)
– všetko zadarmo. ElevenLabs a GPT-4o zapnúť až na merania, ktoré pôjdu do práce,
aby výsledky zodpovedali navrhnutej architektúre (alebo upraviť návrh v práci).
