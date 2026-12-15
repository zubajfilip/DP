"""Gemini poskytovatelia – test iba proti schéme SDK s podvrhnutým klientom (bez siete)."""

from types import SimpleNamespace

import pytest

genai = pytest.importorskip("google.genai")

from robo_server.config import Settings  # noqa: E402
from robo_server.pipeline.gemini import GeminiASR, GeminiTTS  # noqa: E402


class FakeModels:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    async def generate_content(self, **kw):
        self.calls.append(kw)
        return self.resp


def _settings():
    return Settings(gemini_api_key="x", _env_file=None)


async def test_gemini_asr_sends_wav_and_prompt():
    asr = GeminiASR(_settings())
    fake = FakeModels(SimpleNamespace(text=" Prečo je obloha modrá? "))
    asr._client = SimpleNamespace(aio=SimpleNamespace(models=fake))
    assert await asr.transcribe(b"\x00\x00" * 1600, 16000) == "Prečo je obloha modrá?"
    part = fake.calls[0]["contents"][0]
    assert part.inline_data.mime_type == "audio/wav"
    assert part.inline_data.data[:4] == b"RIFF"
    assert fake.calls[0]["config"].thinking_config.thinking_budget == 0  # prepis bez premýšľania


async def test_gemini_tts_returns_pcm_and_requests_audio():
    tts = GeminiTTS(_settings())
    pcm = b"\x01\x00" * 100 + b"\x02"  # nepárny bajt sa odreže
    part = SimpleNamespace(inline_data=SimpleNamespace(data=pcm))
    resp = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])
    fake = FakeModels(resp)
    tts._client = SimpleNamespace(aio=SimpleNamespace(models=fake))
    out = b"".join([c async for c in tts.synthesize("Ahoj")])
    assert out == b"\x01\x00" * 100
    cfg = fake.calls[0]["config"]
    assert cfg.response_modalities == ["AUDIO"]
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Kore"
    assert tts.sample_rate == 24000


async def test_gemini_tts_streaming_aligns_samples():
    s = _settings()
    s.gemini_tts_stream = True
    tts = GeminiTTS(s)

    def chunk(b):
        part = SimpleNamespace(inline_data=SimpleNamespace(data=b))
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    class StreamModels:
        async def generate_content_stream(self, **kw):
            async def gen():
                for b in (b"\x01\x00\x02", b"\x00\x03\x00"):
                    yield chunk(b)
            return gen()

    tts._client = SimpleNamespace(aio=SimpleNamespace(models=StreamModels()))
    out = [c async for c in tts.synthesize("Ahoj")]
    assert b"".join(out) == b"\x01\x00\x02\x00\x03\x00"
    assert all(len(c) % 2 == 0 for c in out)


async def test_llm_reasoning_effort_is_passed_only_when_set():
    from robo_server.pipeline.llm import OpenAIChatLLM

    calls = []

    async def create(**kw):
        calls.append(kw)

        async def gen():
            if False:
                yield None
        return gen()

    for effort in ("none", ""):
        llm = OpenAIChatLLM(Settings(llm_api_key="x", llm_reasoning_effort=effort, _env_file=None))
        llm._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        [t async for t in llm.stream([{"role": "user", "content": "x"}])]
    assert calls[0]["reasoning_effort"] == "none"
    assert "reasoning_effort" not in calls[1]
