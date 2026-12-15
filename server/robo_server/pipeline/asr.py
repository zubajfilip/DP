"""Rozpoznávanie reči (ASR)."""

from __future__ import annotations

from typing import Protocol

from ..audio.codec import pcm_to_wav
from ..config import Settings


class ASR(Protocol):
    async def transcribe(self, pcm: bytes, sample_rate: int) -> str: ...


def asr_prompt(settings: Settings) -> str | None:
    """Whisper prompt nie je inštrukcia, ale „predchádzajúci text“ – štýl a slovník prepisu."""
    p = settings.asr_prompt.replace("{MENO}", settings.assistant_name).strip()
    return p or None


class OpenAIWhisperASR:
    """OpenAI-kompatibilný endpoint ``/audio/transcriptions``.

    Funguje s OpenAI (``whisper-1``, ``gpt-4o-transcribe``) aj s Groq
    (``whisper-large-v3``, ``whisper-large-v3-turbo``), ktorý má bezplatný plán.
    Audio sa posiela ako WAV v pamäti a na serveri sa neukladá (NFR-03).
    """

    def __init__(self, settings: Settings):
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(
            api_key=settings.asr_api_key or settings.openai_api_key or None,
            base_url=settings.asr_base_url or None,
            max_retries=settings.api_max_retries,
        )
        self._model = settings.asr_model
        self._language = settings.asr_language
        self._prompt = asr_prompt(settings)

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        wav = pcm_to_wav(pcm, sample_rate)
        kwargs = {"prompt": self._prompt} if self._prompt else {}
        resp = await self._client.audio.transcriptions.create(
            model=self._model,
            file=("otazka.wav", wav, "audio/wav"),
            language=self._language,
            **kwargs,
        )
        return (resp.text or "").strip()


class LocalWhisperASR:
    """Lokálny Whisper cez faster-whisper (CTranslate2). Bez API a bez poplatkov.

    Na CPU notebooku je ``large-v3-turbo`` v int8 použiteľný na testovanie,
    no latencia bude vyššia ako pri cloudovom API – vhodné ako baseline pre
    porovnanie v kapitole Vyhodnotenie.
    """

    def __init__(self, settings: Settings):
        from faster_whisper import WhisperModel  # voliteľná závislosť

        self._model = WhisperModel(
            settings.local_whisper_model,
            device=settings.local_whisper_device,
            compute_type=settings.local_whisper_compute_type,
        )
        self._language = settings.asr_language
        self._prompt = asr_prompt(settings)

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        import asyncio

        import numpy as np

        from ..audio.codec import resample

        if sample_rate != 16000:
            pcm = resample(pcm, sample_rate, 16000)
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0

        def run() -> str:
            segments, _info = self._model.transcribe(audio, language=self._language, beam_size=1,
                                                 initial_prompt=self._prompt)
            return " ".join(s.text.strip() for s in segments).strip()

        return await asyncio.to_thread(run)


class FakeASR:
    """Offline ASR pre testy: vráti vopred nastavený text."""

    def __init__(self, text: str = "Prečo je obloha modrá?"):
        self.text = text

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        return self.text if pcm else ""


def build_asr(settings: Settings) -> ASR:
    if settings.asr_provider == "fake":
        return FakeASR()
    if settings.asr_provider == "gemini":
        from .gemini import GeminiASR

        return GeminiASR(settings)
    if settings.asr_provider == "local":
        return LocalWhisperASR(settings)
    return OpenAIWhisperASR(settings)
