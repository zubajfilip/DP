"""Poskytovatelia nad Gemini API (balík ``google-genai``, voliteľná závislosť ``.[gemini]``).

Jeden API kľúč (napr. študentský / bezplatný plán Google AI Studio) pokryje
všetky tri kroky: ASR (porozumenie audiu), LLM (cez OpenAI-kompatibilné API,
pozri ``llm.py``) a TTS (natívna syntéza reči, slovenčina je podporovaná podľa
dokumentácie „Speech generation“).

Názvy modelov sa menia rýchlo – sú v konfigurácii (``ROBO_GEMINI_*_MODEL``).
Overené iba proti schéme SDK (google-genai 3.9) a dokumentácii, nie reálnym volaním (nemal som
kľúč) – TODO otestovať. ASR a TTS pre modely 3.x idú cez rozhranie ``interactions``.
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator

from ..audio.codec import pcm_to_wav, wav_to_pcm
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
        self._api = settings.gemini_asr_api
        self._language = settings.gemini_asr_language
        self._thinking_budget = settings.gemini_asr_thinking_budget
        # meno asistenta ako slovník – inak ho prepis ľahko skomolí („Mimi“ -> „mi mi“)
        self._vocabulary = [settings.assistant_name] if settings.assistant_name else []

    async def transcribe(self, pcm: bytes, sample_rate: int) -> str:
        wav = pcm_to_wav(pcm, sample_rate)
        if self._api == "interactions":
            return await self._interactions(wav)
        return await self._generate_content(wav)

    async def _interactions(self, wav: bytes) -> str:
        tcfg: dict = {}
        if self._language:
            tcfg["language_codes"] = [self._language]
        if self._vocabulary:
            tcfg["custom_vocabulary"] = self._vocabulary
        res = await self._client.aio.interactions.create(
            model=self._model,
            input=[{"type": "audio", "data": base64.b64encode(wav).decode(), "mime_type": "audio/wav"}],
            generation_config={"transcription_config": tcfg},
        )
        return (res.output_text or "").strip()

    async def _generate_content(self, wav: bytes) -> str:
        from google.genai import types

        resp = await self._client.aio.models.generate_content(
            model=self._model,
            contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), ASR_PROMPT],
            config=types.GenerateContentConfig(
                temperature=0,
                thinking_config=(types.ThinkingConfig(thinking_budget=self._thinking_budget)
                                 if self._thinking_budget >= 0 else None),
            ),
        )
        return (resp.text or "").strip()


class GeminiTTS:
    """Natívna TTS Gemini; výstup je 16-bit PCM mono 24 kHz.

    Dve rozhrania SDK (``ROBO_GEMINI_TTS_API``):
      * ``interactions`` – modely Gemini 3.8 (``gemini-3.8-flash-tts``), slovenčina je
        v zozname podporovaných jazykov; štýl sa posiela ako anotácia ``speech_metadata``,
        výstup si vyžiadame ako surové PCM (``audio/l16``), lebo predvolene je WAV,
      * ``generate_content`` – staršie modely (``gemini-2.5-*-tts``), ``response_modalities=AUDIO``.
    """

    def __init__(self, settings: Settings):
        self._client = _client(settings)
        self._model = settings.gemini_tts_model
        self._voice = settings.gemini_tts_voice
        self._style = settings.gemini_tts_style
        self._stream = settings.gemini_tts_stream
        self._api = settings.gemini_tts_api
        self.sample_rate = 24000

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        source = self._interactions(text) if self._api == "interactions" else self._generate_content(text)
        carry = b""
        first = True
        async for data in source:
            if first and data[:4] == b"RIFF":  # istota: keby predsa prišiel WAV, zahodíme hlavičku
                data = wav_to_pcm(data)[0]
            first = False
            data = carry + data
            cut = len(data) - len(data) % 2  # zarovnanie na 16-bit vzorky
            carry = data[cut:]
            if cut:
                yield data[:cut]

    async def _interactions(self, text: str) -> AsyncIterator[bytes]:
        content: dict = {"type": "text", "text": text}
        if self._style:
            content["annotations"] = [{"type": "speech_metadata", "style": self._style}]
        kwargs = dict(
            model=self._model,
            input=[{"type": "user_input", "content": [content]}],
            response_format={"type": "audio", "mime_type": "audio/l16", "sample_rate": self.sample_rate},
            generation_config={"speech_config": [{"voice": self._voice}]},
        )
        if self._stream:
            stream = await self._client.aio.interactions.create(**kwargs, stream=True)
            async for event in stream:
                delta = getattr(event, "delta", None)
                if getattr(event, "event_type", "") == "step.delta" and getattr(delta, "type", "") == "audio":
                    yield _b64(delta.data)
            return
        res = await self._client.aio.interactions.create(**kwargs)
        if res.output_audio and res.output_audio.data:
            yield _b64(res.output_audio.data)

    async def _generate_content(self, text: str) -> AsyncIterator[bytes]:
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
        if self._stream:
            stream = await self._client.aio.models.generate_content_stream(
                model=self._model, contents=prompt, config=cfg)
            async for chunk in stream:
                for part in _parts(chunk):
                    yield part
            return
        resp = await self._client.aio.models.generate_content(model=self._model, contents=prompt, config=cfg)
        for data in _parts(resp):
            yield data


def _b64(data) -> bytes:
    return base64.b64decode(data) if isinstance(data, str) else bytes(data)


def _parts(resp) -> list[bytes]:
    out = []
    for cand in resp.candidates or []:
        if not cand.content or not cand.content.parts:
            continue
        for part in cand.content.parts:
            if part.inline_data and part.inline_data.data:
                out.append(part.inline_data.data)
    return out
