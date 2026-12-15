"""MCP nástroje zariadenia (legacy tok 2024-11-05) a povel na hlasitosť."""

import asyncio
import json

from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.intents import VolumeIntent, detect_volume_intent, new_volume
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.tts import FakeTTS
from robo_server.session import Session

from .conftest import silence, tone
from .test_barge_in import _frames

HELLO = {"type": "hello", "version": 1, "transport": "websocket", "features": {"mcp": True},
         "audio_params": {"format": "opus", "sample_rate": 16000, "channels": 1, "frame_duration": 60}}

TOOLS = [
    {"name": "self.get_device_status", "description": "", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "self.audio_speaker.set_volume", "description": "",
     "inputSchema": {"type": "object", "properties": {"volume": {"type": "integer"}}}},
]


class FakeDevice:
    """Odpovedá na MCP požiadavky ako firmvér XiaoZhi."""

    def __init__(self, volume=70):
        self.volume, self.sent, self.session = volume, [], None

    async def send_json(self, m):
        self.sent.append(m)
        if m.get("type") != "mcp":
            return
        p = m["payload"]
        method, rid = p["method"], p["id"]
        if method == "initialize":
            result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif p["params"]["name"] == "self.get_device_status":
            result = {"content": [{"type": "text", "text": json.dumps({"audio_speaker": {"volume": self.volume}})}],
                      "isError": False}
        else:
            self.volume = p["params"]["arguments"]["volume"]
            result = {"content": [{"type": "text", "text": "true"}], "isError": False}
        reply = {"session_id": m["session_id"], "type": "mcp",
                 "payload": {"jsonrpc": "2.0", "id": rid, "result": result}}
        asyncio.get_running_loop().call_soon(
            lambda: asyncio.ensure_future(self.session.on_text(json.dumps(reply))))

    async def send_bytes(self, b):
        pass


async def _session(settings, transcript, volume=70):
    dev = FakeDevice(volume)
    llm = FakeLLM("Odpoveď modelu.")
    s = Session(settings, FakeASR(transcript), llm, FakeTTS(24000, ms_per_char=1),
                dev.send_json, dev.send_bytes, pace_audio=False)
    dev.session = s
    await s.on_text(json.dumps(HELLO))
    for _ in range(100):
        if s.mcp.ready:
            break
        await asyncio.sleep(0.01)
    return s, dev, llm


async def _turn(s):
    await s.on_text(json.dumps({"type": "listen", "state": "start", "mode": "manual"}))
    for f in _frames(tone(900) + silence(300)):
        await s.on_binary(f)
    await s.on_text(json.dumps({"type": "listen", "state": "stop"}))
    await asyncio.wait_for(s._turn_task, 5)


async def test_warmup_lists_tools(settings):
    s, dev, _ = await _session(settings, "x")
    assert s.mcp.ready and s.mcp.has("self.audio_speaker.set_volume")
    await s.close()


async def test_louder_command_sets_volume_without_llm(settings):
    s, dev, llm = await _session(settings, "Hlasnejšie!", volume=50)
    await _turn(s)
    assert dev.volume == 70
    said = [m["text"] for m in dev.sent if m.get("state") == "sentence_start"]
    assert said == ["Dobre, budem hovoriť hlasnejšie."]
    assert llm.calls == []  # model sa nevolal
    await s.close()


async def test_volume_is_clamped_by_parent_limits(settings):
    s, dev, _ = await _session(settings, "Potichu", volume=30)
    await _turn(s)
    assert dev.volume == settings.volume_min
    await s.close()


async def test_question_goes_to_llm(settings):
    s, dev, llm = await _session(settings, "Prečo lev reve tak nahlas?")
    await _turn(s)
    assert dev.volume == 70 and len(llm.calls) >= 1
    await s.close()


async def test_no_mcp_feature_no_warmup(settings):
    dev = FakeDevice()
    s = Session(settings, FakeASR("x"), FakeLLM(), FakeTTS(), dev.send_json, dev.send_bytes)
    hello = dict(HELLO, features={})
    await s.on_text(json.dumps(hello))
    await asyncio.sleep(0.05)
    assert not any(m.get("type") == "mcp" for m in dev.sent)


def test_intents():
    assert detect_volume_intent("Môžeš hovoriť hlasnejšie?") == VolumeIntent("up")
    assert detect_volume_intent("Je to príliš nahlas") == VolumeIntent("down")
    assert detect_volume_intent("Daj hlasitosť na 40") == VolumeIntent("set", 40)
    assert detect_volume_intent("Prečo lev reve tak nahlas?") is None
    assert new_volume(80, VolumeIntent("up"), 20, 20, 90) == 90
    assert new_volume(50, VolumeIntent("set", 5), 20, 20, 90) == 20


def test_unintelligible():
    from robo_server.pipeline.intents import is_unintelligible
    assert is_unintelligible("Ehm…") and is_unintelligible("hmm hmm") and is_unintelligible("")
    assert not is_unintelligible("No.")  # slovenské „áno“
    assert not is_unintelligible("Prečo?")


async def test_mumbling_gets_repeat_request_without_llm(settings):
    s, dev, llm = await _session(settings, "Hmm…")
    await _turn(s)
    said = [m["text"] for m in dev.sent if m.get("state") == "sentence_start"]
    assert " ".join(said) == settings.unclear_reply and llm.calls == []
    await s.close()


def test_intents_tolerate_child_pronunciation():
    # sigmatizmus (š→s), rotacizmus (r→l), prepis bez diakritiky, zjednodušené „ch“
    assert detect_volume_intent("hlasnejsie") == VolumeIntent("up")
    assert detect_volume_intent("Hovol hlasnejši") == VolumeIntent("up")
    assert detect_volume_intent("Plíliš nahlas!") == VolumeIntent("down")
    assert detect_volume_intent("tisie prosím") == VolumeIntent("down")
    assert detect_volume_intent("Stíš sa") == VolumeIntent("down")
    assert detect_volume_intent("Pleco je tráva zelená a nie nahlas?") is None
    assert detect_volume_intent("Kde býva tichý slon?") is None
