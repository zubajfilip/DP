"""Poskytovatelia bez kľúčov: overujeme tvar požiadaviek a spracovanie odpovedí na falošnom klientovi."""

import json
from types import SimpleNamespace

import httpx

from robo_server.config import Settings
from robo_server.pipeline.asr import OpenAIWhisperASR
from robo_server.pipeline.tts import ElevenLabsTTS


def _settings(**kw):
    return Settings(_env_file=None, **kw)


async def _collect(it):
    return [c async for c in it]


async def test_elevenlabs_request_and_sample_alignment():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("xi-api-key")
        seen["body"] = json.loads(request.content)
        # nepárny počet bajtov v prvom kuse – výstup musí byť zarovnaný na 16-bit vzorky
        return httpx.Response(200, content=b"\x01\x02\x03\x04\x05")

    client = httpx.AsyncClient(base_url=ElevenLabsTTS.BASE_URL, transport=httpx.MockTransport(handler))
    s = _settings(elevenlabs_voice_id="v1", elevenlabs_api_key="k", elevenlabs_model="eleven_flash_v2_5",
                  tts_sample_rate=24000)
    chunks = await _collect(ElevenLabsTTS(s, client=client).synthesize("Ahoj"))
    assert seen["url"].endswith("/v1/text-to-speech/v1/stream?output_format=pcm_24000")
    assert seen["key"] == "k"
    assert seen["body"] == {"text": "Ahoj", "model_id": "eleven_flash_v2_5", "language_code": "sk"}
    assert all(len(c) % 2 == 0 for c in chunks) and b"".join(chunks) == b"\x01\x02\x03\x04"


async def test_elevenlabs_multilingual_v2_has_no_language_code():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, content=b"\x00\x00")

    client = httpx.AsyncClient(base_url=ElevenLabsTTS.BASE_URL, transport=httpx.MockTransport(handler))
    s = _settings(elevenlabs_voice_id="v", elevenlabs_model="eleven_multilingual_v2")
    await _collect(ElevenLabsTTS(s, client=client).synthesize("x"))
    assert "language_code" not in bodies[0]


class _FakeTranscriptions:
    def __init__(self, resp):
        self.resp, self.kwargs = resp, None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return self.resp


def _asr(model, resp, **kw):
    asr = OpenAIWhisperASR(_settings(asr_model=model, openai_api_key="x", **kw))
    fake = _FakeTranscriptions(resp)
    asr._client = SimpleNamespace(audio=SimpleNamespace(transcriptions=fake))
    return asr, fake


async def test_whisper_api_uses_segments_and_prompt():
    resp = SimpleNamespace(text="Prečo prší? Ďakujem.", segments=[
        {"text": " Prečo prší?", "no_speech_prob": 0.02, "avg_logprob": -0.3},
        {"text": " Ďakujem.", "no_speech_prob": 0.9, "avg_logprob": -1.6},
    ])
    asr, fake = _asr("whisper-large-v3-turbo", resp, assistant_name="Mimi")
    text = await asr.transcribe(b"\x00\x00" * 1600, 16000)
    assert text == "Prečo prší?" and asr.dropped_segments == 1
    assert fake.kwargs["response_format"] == "verbose_json"
    assert fake.kwargs["language"] == "sk" and "Mimi" in fake.kwargs["prompt"]
    assert fake.kwargs["file"][2] == "audio/wav"


async def test_gpt4o_transcribe_does_not_request_segments():
    asr, fake = _asr("gpt-4o-transcribe", SimpleNamespace(text=" Ahoj ", segments=None))
    assert await asr.transcribe(b"\x00\x00", 16000) == "Ahoj"
    assert "response_format" not in fake.kwargs
