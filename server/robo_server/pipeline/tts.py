"""Syntéza reči (TTS). Všetci poskytovatelia vracajú 16-bit mono PCM."""

from __future__ import annotations

import math
from collections.abc import AsyncIterator
from typing import Protocol

import httpx
import numpy as np

from ..config import Settings


class TTS(Protocol):
    sample_rate: int

    def synthesize(self, text: str) -> AsyncIterator[bytes]: ...


class ElevenLabsTTS:
    """ElevenLabs streaming endpoint ``POST /v1/text-to-speech/{voice_id}/stream``.

    Žiadame priamo PCM (``output_format=pcm_16000`` / ``pcm_24000``), aby server
    nemusel dekódovať MP3 – výsledok sa rovno kóduje do Opusu pre zariadenie.
    """

    BASE_URL = "https://api.elevenlabs.io"

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        if not settings.elevenlabs_voice_id:
            raise ValueError("ROBO_ELEVENLABS_VOICE_ID nie je nastavené")
        self.sample_rate = settings.tts_sample_rate
        self._voice = settings.elevenlabs_voice_id
        self._model = settings.elevenlabs_model
        self._key = settings.elevenlabs_api_key
        self._client = client or httpx.AsyncClient(base_url=self.BASE_URL, timeout=30)

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        url = f"/v1/text-to-speech/{self._voice}/stream"
        params = {"output_format": f"pcm_{self.sample_rate}"}
        body: dict[str, str] = {"text": text, "model_id": self._model}
        # ``language_code`` podľa dokumentácie SDK nepodporuje multilingual_v2;
        # pri novších modeloch (napr. Flash v2.5) ním vynútime slovenčinu.
        if "multilingual_v2" not in self._model:
            body["language_code"] = "sk"
        headers = {"xi-api-key": self._key}
        async with self._client.stream("POST", url, params=params, json=body, headers=headers) as r:
            r.raise_for_status()
            carry = b""
            async for chunk in r.aiter_bytes():
                data = carry + chunk
                # zarovnanie na celé 16-bit vzorky
                cut = len(data) - (len(data) % 2)
                carry = data[cut:]
                if cut:
                    yield data[:cut]


class OpenAITTS:
    """OpenAI ``audio.speech`` s výstupom ``pcm`` (24 kHz, 16-bit, mono)."""

    def __init__(self, settings: Settings):
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=settings.openai_api_key or None)
        self._model = settings.openai_tts_model
        self._voice = settings.openai_tts_voice
        self.sample_rate = 24000

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        async with self._client.audio.speech.with_streaming_response.create(
            model=self._model, voice=self._voice, input=text, response_format="pcm"
        ) as resp:
            carry = b""
            async for chunk in resp.iter_bytes():
                data = carry + chunk
                cut = len(data) - (len(data) % 2)
                carry = data[cut:]
                if cut:
                    yield data[:cut]


class PiperTTS:
    """Lokálna neurálna TTS Piper (balík ``piper-tts``), slovenský hlas ``sk_SK-lili-medium``.

    Model (.onnx + .onnx.json) sa stiahne z https://huggingface.co/rhasspy/piper-voices.
    Hlas je trénovaný na dátach s licenciou CC0 (podľa MODEL_CARD); je to dospelý ženský
    hlas, takže pre detskú cieľovú skupinu ide skôr o bezplatnú náhradu na testovanie.
    """

    def __init__(self, settings: Settings):
        try:  # piper-tts >= 1.4 premenoval balík na ``piper_tts``
            from piper_tts import PiperVoice  # voliteľná závislosť
        except ImportError:  # pragma: no cover
            from piper import PiperVoice

        self._voice = PiperVoice.load(settings.piper_model_path)
        self.sample_rate = self._voice.config.sample_rate  # 22050 Hz pre lili-medium

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        import asyncio

        chunks = await asyncio.to_thread(lambda: list(self._voice.synthesize(text)))
        for ch in chunks:
            yield ch.audio_int16_bytes


class FakeTTS:
    """Generuje tón, ktorého dĺžka je úmerná dĺžke textu (pre testy a demo bez API)."""

    def __init__(self, sample_rate: int = 24000, ms_per_char: int = 20):
        self.sample_rate = sample_rate
        self.ms_per_char = ms_per_char

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        n = int(self.sample_rate * len(text) * self.ms_per_char / 1000)
        t = np.arange(n) / self.sample_rate
        tone = (3000 * np.sin(2 * math.pi * 440 * t)).astype("<i2").tobytes()
        step = self.sample_rate // 10 * 2  # 100 ms
        for i in range(0, len(tone), step):
            yield tone[i : i + step]


def build_tts(settings: Settings) -> TTS:
    if settings.tts_provider == "fake":
        return FakeTTS(settings.tts_sample_rate)
    if settings.tts_provider == "gemini":
        from .gemini import GeminiTTS

        return GeminiTTS(settings)
    if settings.tts_provider == "piper":
        return PiperTTS(settings)
    if settings.tts_provider == "openai":
        return OpenAITTS(settings)
    return ElevenLabsTTS(settings)
