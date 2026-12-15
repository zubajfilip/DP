"""Poskytovatelia nad Gemini API (balík ``google-genai``, voliteľná závislosť ``.[gemini]``).

Jeden API kľúč (napr. študentský / bezplatný plán Google AI Studio) pokryje
všetky tri kroky: ASR (porozumenie audiu), LLM (cez OpenAI-kompatibilné API,
pozri ``llm.py``) a TTS (natívna syntéza reči, slovenčina je podporovaná podľa
dokumentácie „Speech generation“).

Názvy modelov sa menia rýchlo – sú v konfigurácii (``ROBO_GEMINI_*_MODEL``).
Overené iba proti schéme SDK, nie reálnym volaním (nemal som kľúč) – TODO otestovať.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from ..audio.codec import pcm_to_wav
from ..config import Settings

ASR_PROMPT = (
    "Prepíš presne, čo hovorí dieťa v tejto nahrávke. Jazyk je slovenčina. "
    "Vráť iba samotný prepis bez úvodzoviek a komentárov. Ak v nahrávke nie je reč, vráť prázdny text."
)


def _client(settings: Settings):
    from google import genai

    return genai.Client(api_key=settings.gemini_api_key or None)


class GeminiASR:
    def __init__(self, settings: Settings):
        self._client = _client(settings)
        self._model = settings.gemini_asr_model

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        from google.genai import types

        wav = pcm_to_wav(pcm, sample_rate)
        resp = await self._client.aio.models.generate_content(
            model=self._model,
            contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), ASR_PROMPT],
            config=types.GenerateContentConfig(temperature=0),
        )
        return (resp.text or "").strip()


class GeminiTTS:
    """Natívna TTS Gemini; výstup je 16-bit PCM mono 24 kHz."""

    def __init__(self, settings: Settings):
        self._client = _client(settings)
        self._model = settings.gemini_tts_model
        self._voice = settings.gemini_tts_voice
        self._style = settings.gemini_tts_style
        self.sample_rate = 24000

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        from google.genai import types

        prompt = f"{self._style}: {text}" if self._style else text
        cfg = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self._voice)
                )
            ),
        )
        resp = await self._client.aio.models.generate_content(model=self._model, contents=prompt, config=cfg)
        for part in resp.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                data = part.inline_data.data
                yield data[: len(data) - len(data) % 2]
