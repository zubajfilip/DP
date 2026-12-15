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
    asr = GeminiASR(Settings(gemini_api_key="x", gemini_asr_api="generate_content",
                             gemini_asr_model="gemini-2.5-flash", gemini_asr_thinking_budget=0,
                             _env_file=None))
    fake = FakeModels(SimpleNamespace(text=" Prečo je obloha modrá? "))
    asr._client = SimpleNamespace(aio=SimpleNamespace(models=fake))
    assert await asr.transcribe(b"\x00\x00" * 1600, 16000) == "Prečo je obloha modrá?"
    part = fake.calls[0]["contents"][0]
    assert part.inline_data.mime_type == "audio/wav"
    assert part.inline_data.data[:4] == b"RIFF"
    assert fake.calls[0]["config"].thinking_config.thinking_budget == 0  # prepis bez premýšľania


def _legacy():
    return Settings(gemini_api_key="x", gemini_tts_api="generate_content",
                    gemini_tts_model="gemini-2.5-flash-preview-tts", _env_file=None)


async def test_gemini_tts_returns_pcm_and_requests_audio():
    tts = GeminiTTS(_legacy())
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
    s = _legacy()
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


class FakeInteractions:
    def __init__(self, result):
        self.result, self.calls = result, []

    async def create(self, **kw):
        self.calls.append(kw)
        return self.result


async def test_interactions_tts_requests_raw_pcm_with_style_and_voice():
    import base64
    tts = GeminiTTS(_settings())
    pcm = b"\x01\x00" * 50
    fake = FakeInteractions(SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(pcm).decode())))
    tts._client = SimpleNamespace(aio=SimpleNamespace(interactions=fake))
    assert b"".join([c async for c in tts.synthesize("Ahoj")]) == pcm
    kw = fake.calls[0]
    assert kw["model"] == "gemini-3.8-flash-tts"
    assert kw["response_format"]["mime_type"] == "audio/l16"
    assert kw["generation_config"] == {"speech_config": [{"voice": "Kore"}]}
    content = kw["input"][0]["content"][0]
    assert content["text"] == "Ahoj" and content["annotations"][0]["type"] == "speech_metadata"


async def test_interactions_tts_strips_wav_header_if_returned():
    import base64
    from robo_server.audio.codec import pcm_to_wav
    tts = GeminiTTS(_settings())
    pcm = b"\x05\x00" * 40
    fake = FakeInteractions(SimpleNamespace(output_audio=SimpleNamespace(
        data=base64.b64encode(pcm_to_wav(pcm, 24000)).decode())))
    tts._client = SimpleNamespace(aio=SimpleNamespace(interactions=fake))
    assert b"".join([c async for c in tts.synthesize("Ahoj")]) == pcm


async def test_interactions_tts_streaming_collects_audio_deltas():
    import base64
    s = _settings()
    s.gemini_tts_stream = True
    tts = GeminiTTS(s)

    def ev(kind, data=b""):
        return SimpleNamespace(event_type=kind,
                               delta=SimpleNamespace(type="audio", data=base64.b64encode(data).decode()))

    async def gen():
        for e in (ev("step.start"), ev("step.delta", b"\x01\x00\x02"), ev("step.delta", b"\x00"),
                  ev("interaction.complete")):
            yield e

    fake = FakeInteractions(gen())
    tts._client = SimpleNamespace(aio=SimpleNamespace(interactions=fake))
    out = [c async for c in tts.synthesize("Ahoj")]
    assert b"".join(out) == b"\x01\x00\x02\x00" and all(len(c) % 2 == 0 for c in out)
    assert fake.calls[0]["stream"] is True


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


async def test_transcribe_model_via_interactions_with_language_and_vocabulary():
    import base64
    asr = GeminiASR(Settings(gemini_api_key="x", assistant_name="Mimi", _env_file=None))
    fake = FakeInteractions(SimpleNamespace(output_text=" Ahoj Mimi, prečo prší? "))
    asr._client = SimpleNamespace(aio=SimpleNamespace(interactions=fake))
    assert await asr.transcribe(b"\x00\x00" * 1600, 16000) == "Ahoj Mimi, prečo prší?"
    kw = fake.calls[0]
    assert kw["model"] == "gemini-3.5-transcribe"
    audio = kw["input"][0]
    assert audio["type"] == "audio" and base64.b64decode(audio["data"])[:4] == b"RIFF"
    assert kw["generation_config"]["transcription_config"] == {
        "language_codes": ["sk-SK"], "custom_vocabulary": ["Mimi"]}
