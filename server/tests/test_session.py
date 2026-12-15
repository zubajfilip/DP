import json

from fastapi.testclient import TestClient

from robo_server.audio.codec import OpusEncoder
from robo_server.main import create_app
from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.tts import FakeTTS

from .conftest import silence, tone

HELLO = {"type": "hello", "version": 1, "transport": "websocket",
         "audio_params": {"format": "opus", "sample_rate": 16000, "channels": 1,
                          "frame_duration": 60}}


def _frames(pcm):
    enc = OpusEncoder(16000, 1, 60)
    return enc.feed(pcm) + enc.flush()


def _app(settings, llm=None):
    return create_app(settings, asr=FakeASR("Prečo je obloha modrá?"),
                      llm=llm or FakeLLM("Dobrá otázka! Čo myslíš, akú farbu má slnko?"),
                      tts=FakeTTS(24000, ms_per_char=5))


def _receive_until_tts_stop(ws):
    msgs, audio = [], 0
    while True:
        m = ws.receive()
        if m.get("bytes") is not None:
            audio += 1
            continue
        msg = json.loads(m["text"])
        msgs.append(msg)
        if msg["type"] == "tts" and msg["state"] == "stop":
            return msgs, audio


def test_ota_returns_websocket_url(settings):
    client = TestClient(_app(settings))
    r = client.post("/xiaozhi/ota/", json={"application": {"version": "2.0.0"}},
                    headers={"Device-Id": "aa:bb", "Client-Id": "x"})
    assert r.status_code == 200
    body = r.json()
    assert body["websocket"]["url"].endswith("/xiaozhi/v1/")
    assert body["firmware"]["version"] == "2.0.0"
    assert "activation" not in body


def test_full_turn_auto_mode(settings):
    llm = FakeLLM("Dobrá otázka! Čo myslíš, akú farbu má slnko?")
    app = _app(settings, llm)
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        hello = ws.receive_json()
        assert hello["type"] == "hello" and hello["session_id"]
        ws.send_text(json.dumps({"session_id": hello["session_id"], "type": "listen",
                                 "state": "start", "mode": "auto"}))
        for f in _frames(tone(900) + silence(1200)):
            ws.send_bytes(f)
        msgs, audio = _receive_until_tts_stop(ws)

    types = [(m["type"], m.get("state")) for m in msgs if m["type"] != "llm"]
    assert {"session_id": hello["session_id"], "type": "llm", "emotion": "thinking", "text": "🤔"} in msgs
    assert ("stt", None) in types
    assert types[types.index(("stt", None)) + 1] == ("tts", "start")
    sentences = [m["text"] for m in msgs if m.get("state") == "sentence_start"]
    assert sentences == ["Dobrá otázka!", "Čo myslíš, akú farbu má slnko?"]
    assert audio > 0
    # systémový prompt je prvý a obsahuje personalizáciu
    conv = llm.calls[0]
    assert conv[0]["role"] == "system"
    assert "Vek dieťaťa: 6" in conv[0]["content"]
    assert conv[-1] == {"role": "user", "content": "Prečo je obloha modrá?"}


def test_manual_mode_and_memory(settings):
    llm = FakeLLM("Áno, to je pravda.")
    app = _app(settings, llm)
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        for _ in range(2):
            ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                     "mode": "manual"}))
            for f in _frames(tone(600)):
                ws.send_bytes(f)
            ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
            _receive_until_tts_stop(ws)
    # druhé konverzačné volanie LLM obsahuje predchádzajúcu otočku
    conv = [c for c in llm.calls if "Voláš sa" in c[0]["content"]]
    roles = [m["role"] for m in conv[-1]]
    assert roles == ["system", "user", "assistant", "user"]


def test_metrics_written(settings):
    app = _app(settings)
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                 "mode": "manual"}))
        for f in _frames(tone(600)):
            ws.send_bytes(f)
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
        _receive_until_tts_stop(ws)
    lines = open(settings.metrics_path).read().splitlines()
    rec = json.loads(lines[-1])
    assert rec["error"] is None
    assert rec["first_audio_ms"] is not None and rec["first_audio_ms"] >= rec["asr_ms"]
    assert "Prečo" not in lines[-1]  # obsah konverzácie sa neloguje


def test_token_auth_rejects(settings):
    settings.device_token = "secret"
    app = _app(settings)
    client = TestClient(app)
    import pytest
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/xiaozhi/v1/") as ws:
            ws.receive_text()
    with client.websocket_connect("/xiaozhi/v1/", headers={"Authorization": "Bearer secret"}) as ws:
        ws.send_text(json.dumps(HELLO))
        assert ws.receive_json()["type"] == "hello"


class _HangingASR:
    async def transcribe(self, pcm, rate):
        import asyncio
        await asyncio.sleep(10)


def test_asr_timeout_speaks_fallback(settings):
    settings.asr_timeout_s = 0.2
    app = create_app(settings, asr=_HangingASR(), llm=FakeLLM(), tts=FakeTTS(24000, ms_per_char=2))
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                 "mode": "manual"}))
        for f in _frames(tone(600)):
            ws.send_bytes(f)
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
        msgs, audio = _receive_until_tts_stop(ws)
    assert any(m.get("text") == settings.fallback_reply for m in msgs)
    assert audio > 0
    rec = json.loads(open(settings.metrics_path).read().splitlines()[-1])
    assert rec["error"] == "TimeoutError"


def test_silence_in_auto_mode_is_not_sent_to_asr(settings):
    settings.max_utterance_s = 1.0

    class CountingASR(FakeASR):
        calls = 0

        async def transcribe(self, pcm, rate):
            CountingASR.calls += 1
            return await super().transcribe(pcm, rate)

    app = create_app(settings, asr=CountingASR(), llm=FakeLLM(), tts=FakeTTS(24000, ms_per_char=2))
    with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
        ws.send_text(json.dumps(HELLO))
        sid = ws.receive_json()["session_id"]
        ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start", "mode": "auto"}))
        for f in _frames(silence(1500)):
            ws.send_bytes(f)
        # potom reálna otázka – musí prejsť
        for f in _frames(tone(900) + silence(1200)):
            ws.send_bytes(f)
        _receive_until_tts_stop(ws)
    assert CountingASR.calls == 1


async def test_wake_event_is_logged(tmp_path):
    import json

    from robo_server.metrics import MetricsSink

    sink = MetricsSink(str(tmp_path / "turns.jsonl"))
    e = sink.event("wake", session_id="s", text="Ahoj Mimi")
    rows = [json.loads(x) for x in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert rows == [e] and rows[0]["event"] == "wake" and "ts" in rows[0]


def test_emoji_only_reply_speaks_fallback_and_stars_are_not_read(settings):
    for reply, expect in [("😊", settings.fallback_reply), ("*usmeje sa* Ahoj, ako sa máš?", "Ahoj, ako sa máš?")]:
        app = _app(settings, llm=FakeLLM(reply))
        with TestClient(app) as client, client.websocket_connect("/xiaozhi/v1/") as ws:
            ws.send_text(json.dumps(HELLO))
            sid = ws.receive_json()["session_id"]
            ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "start",
                                     "mode": "manual"}))
            for f in _frames(tone(600)):
                ws.send_bytes(f)
            ws.send_text(json.dumps({"session_id": sid, "type": "listen", "state": "stop"}))
            msgs, audio = _receive_until_tts_stop(ws)
        spoken = [m["text"] for m in msgs if m.get("state") == "sentence_start"]
        assert " ".join(spoken) == expect and audio > 0
