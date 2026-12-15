"""Konfigurácia servera načítaná z premenných prostredia (prefix ``ROBO_``) alebo zo súboru ``.env``."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ROBO_", env_file=".env", extra="ignore")

    # --- sieť ---
    host: str = "0.0.0.0"
    port: int = 8000
    # Verejná adresa WebSocketu, ktorú OTA endpoint pošle zariadeniu
    # (napr. wss://robo.example.sk/xiaozhi/v1/). Ak je prázdna, odvodí sa z požiadavky.
    public_ws_url: str = ""
    # Ak je nastavený, zariadenie musí poslať hlavičku ``Authorization: Bearer <token>``.
    device_token: str = ""

    # --- výber poskytovateľov (``fake`` = offline režim pre testy a vývoj bez API kľúčov) ---
    # ``openai`` = ľubovoľné OpenAI-kompatibilné API (OpenAI, Groq, Gemini, Ollama...),
    # líši sa iba ``*_base_url``, ``*_api_key`` a ``*_model``. Pozri docs/providers.md.
    asr_provider: Literal["openai", "local", "fake"] = "openai"
    llm_provider: Literal["openai", "fake"] = "openai"
    tts_provider: Literal["elevenlabs", "openai", "piper", "fake"] = "elevenlabs"

    # --- OpenAI a OpenAI-kompatibilné API ---
    openai_api_key: str = ""
    asr_base_url: str = ""  # prázdne = api.openai.com; Groq: https://api.groq.com/openai/v1
    asr_api_key: str = ""  # prázdne = openai_api_key
    asr_model: str = "whisper-1"  # Groq: whisper-large-v3-turbo
    asr_language: str = "sk"
    llm_base_url: str = ""  # Gemini: https://generativelanguage.googleapis.com/v1beta/openai/
    llm_api_key: str = ""  # prázdne = openai_api_key
    llm_model: str = "gpt-4o"

    # --- lokálne ASR (faster-whisper, voliteľná závislosť ``.[local]``) ---
    local_whisper_model: str = "large-v3-turbo"
    local_whisper_device: str = "auto"
    local_whisper_compute_type: str = "int8"

    # --- Piper TTS (lokálne, voliteľná závislosť ``.[local]``) ---
    piper_model_path: str = "models/sk_SK-lili-medium.onnx"
    llm_temperature: float = 0.6
    llm_max_tokens: int = 200
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "alloy"

    # --- ElevenLabs ---
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model: str = "eleven_multilingual_v2"

    # --- audio ---
    # Downlink (server -> zariadenie). Firmvér XiaoZhi po dekódovaní prevzorkuje na výstup zariadenia.
    tts_sample_rate: Literal[16000, 24000] = 24000
    frame_duration_ms: int = 60

    # --- detekcia konca reči (server-side VAD pre režim ``auto``) ---
    vad_provider: Literal["energy", "silero"] = "energy"
    silero_model_path: str = "models/silero_vad.onnx"
    silero_threshold: float = 0.5
    vad_energy_threshold: float = 500.0  # RMS na 16-bit PCM
    vad_silence_ms: int = 800  # ticho, po ktorom sa otázka považuje za ukončenú
    vad_min_speech_ms: int = 300
    max_utterance_s: float = 10.0  # FR-02 / návrh: max. 10 s záznamu

    # --- personalizácia (FR-07) – zatiaľ globálne, neskôr z DB podľa Device-Id ---
    child_age: int = 6
    child_interests: str = "zvieratá, vesmír, dinosaury"
    assistant_name: str = "Robo"

    # --- správanie relácie ---
    greeting_on_wake: str = ""  # napr. "Ahoj, počúvam ťa." – prázdne = bez pozdravu
    send_emotions: bool = True  # posielať zariadeniu {"type":"llm","emotion":...} pre displej
    topic_log_enabled: bool = True  # FR-08: po otočke klasifikovať tému (iba kategória)

    # --- úložisko a rodičovské API ---
    db_path: str = "data/robo.db"
    admin_token: str = ""  # prázdne = rodičovské API vypnuté

    # --- pamäť a logy ---
    memory_max_turns: int = 8
    metrics_path: str = "logs/turns.jsonl"


@lru_cache
def get_settings() -> Settings:
    return Settings()
