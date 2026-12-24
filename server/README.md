# robo-server

Serverová časť hlasového spoločníka. Podrobnosti v [hlavnom README](../README.md).

```bash
pip install -e ".[dev]"      # vývoj a testy
pip install -e ".[local]"    # faster-whisper, Piper, Silero VAD (onnxruntime)
pytest                       # pokrytie: pytest --cov=robo_server
robo-server
```

## Nastavenia

Všetko sa nastavuje premennými prostredia alebo v `server/.env` (vzor: `.env.example`,
varianty A / G / B / C). Zdôvodnenia volieb sú v [docs/decisions.md](../docs/decisions.md).
Úplný zoznam s predvolenými hodnotami (generované z `robo_server/config.py`):

| premenná | predvolená hodnota |
|---|---|
| `ROBO_HOST` | `'0.0.0.0'` |
| `ROBO_PORT` | `8000` |
| `ROBO_PUBLIC_WS_URL` | (prázdne) |
| `ROBO_DEVICE_TOKEN` | (prázdne) |
| `ROBO_ASR_PROVIDER` | `'openai'` |
| `ROBO_LLM_PROVIDER` | `'openai'` |
| `ROBO_TTS_PROVIDER` | `'elevenlabs'` |
| `ROBO_OPENAI_API_KEY` | (prázdne) |
| `ROBO_ASR_BASE_URL` | (prázdne) |
| `ROBO_ASR_API_KEY` | (prázdne) |
| `ROBO_ASR_MODEL` | `'whisper-1'` |
| `ROBO_ASR_LANGUAGE` | `'sk'` |
| `ROBO_ASR_HALLUCINATION_FILTER` | `True` |
| `ROBO_ASR_HALLUCINATION_PHRASES_PATH` | (prázdne) |
| `ROBO_ASR_SEGMENT_FILTER` | `True` |
| `ROBO_ASR_NO_SPEECH_THRESHOLD` | `0.6` |
| `ROBO_ASR_LOGPROB_THRESHOLD` | `-1.0` |
| `ROBO_ASR_PROMPT` | `'Dieťa sa po slovensky rozpráva s hlasovým …'` |
| `ROBO_LLM_BASE_URL` | (prázdne) |
| `ROBO_LLM_API_KEY` | (prázdne) |
| `ROBO_LLM_MODEL` | `'gpt-4o'` |
| `ROBO_LLM_TEMPERATURE` | `0.6` |
| `ROBO_LLM_REASONING_EFFORT` | (prázdne) |
| `ROBO_LLM_MAX_TOKENS` | `200` |
| `ROBO_OPENAI_TTS_MODEL` | `'gpt-4o-mini-tts'` |
| `ROBO_OPENAI_TTS_VOICE` | `'alloy'` |
| `ROBO_GEMINI_API_KEY` | (prázdne) |
| `ROBO_GEMINI_ASR_API` | `'interactions'` |
| `ROBO_GEMINI_ASR_MODEL` | `'gemini-3.5-transcribe'` |
| `ROBO_GEMINI_ASR_LANGUAGE` | `'sk-SK'` |
| `ROBO_GEMINI_ASR_THINKING_BUDGET` | `-1` |
| `ROBO_GEMINI_TTS_MODEL` | `'gemini-3.8-flash-tts'` |
| `ROBO_GEMINI_TTS_API` | `'interactions'` |
| `ROBO_GEMINI_TTS_VOICE` | `'Kore'` |
| `ROBO_GEMINI_TTS_STREAM` | `False` |
| `ROBO_GEMINI_TTS_STYLE` | `'Povedz pokojne a priateľsky, ako keď hovor…'` |
| `ROBO_LOCAL_WHISPER_MODEL` | `'large-v3-turbo'` |
| `ROBO_LOCAL_WHISPER_DEVICE` | `'auto'` |
| `ROBO_LOCAL_WHISPER_COMPUTE_TYPE` | `'int8'` |
| `ROBO_PIPER_MODEL_PATH` | `'models/sk_SK-lili-medium.onnx'` |
| `ROBO_ELEVENLABS_API_KEY` | (prázdne) |
| `ROBO_ELEVENLABS_VOICE_ID` | (prázdne) |
| `ROBO_ELEVENLABS_MODEL` | `'eleven_multilingual_v2'` |
| `ROBO_TTS_SAMPLE_RATE` | `24000` |
| `ROBO_FRAME_DURATION_MS` | `60` |
| `ROBO_VAD_PROVIDER` | `'energy'` |
| `ROBO_SILERO_MODEL_PATH` | `'models/silero_vad.onnx'` |
| `ROBO_SILERO_THRESHOLD` | `0.5` |
| `ROBO_VAD_ENERGY_THRESHOLD` | `500.0` |
| `ROBO_VAD_SILENCE_MS` | `800` |
| `ROBO_VAD_MIN_SPEECH_MS` | `300` |
| `ROBO_MAX_UTTERANCE_S` | `10.0` |
| `ROBO_CHILD_AGE` | `6` |
| `ROBO_CHILD_INTERESTS` | `'zvieratá, vesmír, dinosaury'` |
| `ROBO_ASSISTANT_NAME` | `'Robo'` |
| `ROBO_GREETING_ON_WAKE` | (prázdne) |
| `ROBO_SEND_EMOTIONS` | `True` |
| `ROBO_BARGE_IN` | `True` |
| `ROBO_BARGE_IN_MIN_SPEECH_MS` | `400` |
| `ROBO_TOPIC_LOG_ENABLED` | `True` |
| `ROBO_DEVICE_TOOLS` | `True` |
| `ROBO_VOLUME_STEP` | `20` |
| `ROBO_VOLUME_MIN` | `20` |
| `ROBO_VOLUME_MAX` | `90` |
| `ROBO_OUTPUT_GUARD` | `'none'` |
| `ROBO_GUARD_MODEL` | `'omni-moderation-latest'` |
| `ROBO_GUARD_TIMEOUT_S` | `3.0` |
| `ROBO_GUARD_FAIL_CLOSED` | `True` |
| `ROBO_GUARD_REPLY` | `'Na toto sa radšej opýtaj mamy alebo ocka. …'` |
| `ROBO_SAFETY_REPLY` | `'Je dobre, že mi to hovoríš. …'` |
| `ROBO_DB_PATH` | `'data/robo.db'` |
| `ROBO_ADMIN_TOKEN` | (prázdne) |
| `ROBO_ASR_TIMEOUT_S` | `10.0` |
| `ROBO_LLM_FIRST_TOKEN_TIMEOUT_S` | `10.0` |
| `ROBO_API_MAX_RETRIES` | `1` |
| `ROBO_FALLBACK_REPLY` | `'Prepáč, teraz ti neviem odpovedať. Skúsime…'` |
| `ROBO_UNCLEAR_REPLY` | `'Prepáč, to mi ušlo. Povieš to ešte raz?'` |
| `ROBO_CHILD_NAME_IN_PROMPT` | `False` |
| `ROBO_MEMORY_MAX_TURNS` | `8` |
| `ROBO_MEMORY_TTL_S` | `300.0` |
| `ROBO_METRICS_PATH` | `'logs/turns.jsonl'` |
