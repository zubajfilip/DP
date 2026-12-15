"""Kontrola pred zapojením dosky (robo-check) s falošnými poskytovateľmi."""

from robo_server.check import run_check
from robo_server.config import Settings
from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.tts import FakeTTS


class BrokenLLM:
    async def stream(self, messages):
        raise RuntimeError("401 Invalid API Key")
        yield ""  # pragma: no cover


async def test_all_ok():
    r = await run_check(Settings(), "Prečo prší?", asr=FakeASR("ahoj"), llm=FakeLLM("Lebo mraky. *smeje sa*"),
                        tts=FakeTTS())
    assert r.ok
    assert [s.name for s in r.steps] == ["LLM", "TTS", "ASR"]
    assert "smeje" not in r.steps[0].detail  # odpoveď je očistená ako v relácii


async def test_llm_failure_still_checks_tts_and_asr():
    r = await run_check(Settings(), "x", asr=FakeASR("ahoj"), llm=BrokenLLM(), tts=FakeTTS())
    assert not r.ok
    assert not r.steps[0].ok and "Invalid API Key" in r.steps[0].detail
    assert r.steps[1].ok and r.steps[2].ok
    assert any("CHYBA" in line for line in r.lines())
