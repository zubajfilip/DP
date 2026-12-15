import asyncio
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from robo_server.pipeline.guard import (GuardRunner, GuardVerdict, LLMGuard, NoGuard,
                                        OpenAIModerationGuard)
from robo_server.pipeline.llm import FakeLLM

from .conftest import silence, tone
from .test_session import HELLO, _app, _frames, _receive_until_tts_stop


class BlockWord:
    def __init__(self, word):
        self.word, self.seen = word, []

    async def check(self, text, question=""):
        self.seen.append(text)
        return GuardVerdict(self.word not in text, "test")


class Slow:
    async def check(self, text, question=""):
        await asyncio.sleep(1)
        return GuardVerdict(True)


async def test_runner_disabled_for_no_guard():
    r = GuardRunner(NoGuard(), 1, True)
    assert not r.enabled and (await r.check("čokoľvek")).safe


async def test_runner_fail_closed_and_open():
    closed = await GuardRunner(Slow(), 0.01, True).check("x")
    opened = await GuardRunner(Slow(), 0.01, False).check("x")
    assert not closed.safe and closed.reason.startswith("error:")
    assert opened.safe


async def test_llm_guard_parses_verdict():
    assert (await LLMGuard(FakeLLM("VHODNE")).check("Mačky radi spia.")).safe
    assert not (await LLMGuard(FakeLLM("NEVHODNE")).check("...")).safe


async def test_openai_guard_reports_categories(settings):
    class Cats:
        def model_dump(self, by_alias=True):
            return {"violence": True, "sexual": False}

    async def create(model, input):
        return SimpleNamespace(results=[SimpleNamespace(flagged=True, categories=Cats())])

    client = SimpleNamespace(moderations=SimpleNamespace(create=create))
    v = await OpenAIModerationGuard(settings, client=client).check("...")
    assert not v.safe and v.reason == "violence"


def test_blocked_sentence_is_replaced_and_rest_dropped(settings):
    llm = FakeLLM("Dobrá otázka! Toto je ZLÁ veta. A toto sa už nepovie.")
    app = _app(settings, llm)
    guard = BlockWord("ZLÁ")
    app.state.guard = GuardRunner(guard, 1, True)
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start", "mode": "auto"}))
        for f in _frames(tone(900) + silence(1200)):
            ws.send_bytes(f)
        msgs, audio = _receive_until_tts_stop(ws)
    said = [m["text"] for m in msgs if m.get("state") == "sentence_start"]
    assert said == ["Dobrá otázka!", settings.guard_reply]
    assert len(guard.seen) == 2
    assert audio > 0
