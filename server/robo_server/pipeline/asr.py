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


def _get(seg, key: str, default: float = 0.0) -> float:
    v = seg.get(key, default) if isinstance(seg, dict) else getattr(seg, key, default)
    return default if v is None else float(v)


def _text(seg) -> str:
    t = seg.get("text", "") if isinstance(seg, dict) else getattr(seg, "text", "")
    return (t or "").strip()


def is_silent_segment(seg, no_speech_threshold: float, logprob_threshold: float) -> bool:
    """Rovnaké pravidlo ako ``openai/whisper`` (transcribe.py): model si myslí, že je ticho,
    A ZÁROVEŇ si nie je istý textom. Samotná nízka istota nestačí – detská reč ju má často."""
    return (_get(seg, "no_speech_prob") > no_speech_threshold
            and _get(seg, "avg_logprob") < logprob_threshold)


def join_segments(segments, settings: Settings) -> tuple[str, int]:
    """Spojí segmenty; ak je filter zapnutý, vynechá tiché. Vráti (text, počet vynechaných)."""
    kept, dropped = [], 0
    for seg in segments or []:
        if settings.asr_segment_filter and is_silent_segment(
                seg, settings.asr_no_speech_threshold, settings.asr_logprob_threshold):
            dropped += 1
            continue
        t = _text(seg)
        if t:
            kept.append(t)
    return " ".join(kept).strip(), dropped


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
        self._settings = settings
        # verbose_json so segmentmi a istotou podporujú iba modely Whisper (gpt-4o-transcribe nie)
        self._segments = settings.asr_segment_filter and "whisper" in self._model.lower()
        self.dropped_segments = 0

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        wav = pcm_to_wav(pcm, sample_rate)
        kwargs = {"prompt": self._prompt} if self._prompt else {}
        if self._segments:
            kwargs["response_format"] = "verbose_json"
        resp = await self._client.audio.transcriptions.create(
            model=self._model,
            file=("otazka.wav", wav, "audio/wav"),
            language=self._language,
            **kwargs,
        )
        segments = getattr(resp, "segments", None)
        if self._segments and segments:
            text, self.dropped_segments = join_segments(segments, self._settings)
            return text
        self.dropped_segments = 0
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
        self._settings = settings
        self.dropped_segments = 0

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        import asyncio

        import numpy as np

        from ..audio.codec import resample

        if sample_rate != 16000:
            pcm = resample(pcm, sample_rate, 16000)
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0

        def run() -> tuple[str, int]:
            segments, _info = self._model.transcribe(audio, language=self._language, beam_size=1,
                                                 initial_prompt=self._prompt)
            return join_segments(list(segments), self._settings)

        text, self.dropped_segments = await asyncio.to_thread(run)
        return text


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
