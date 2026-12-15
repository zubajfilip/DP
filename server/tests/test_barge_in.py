"""Prerušenie odpovede (abort zo zariadenia a barge-in v režime realtime)."""

import asyncio

from robo_server.audio.codec import OpusEncoder
from robo_server.pipeline.asr import FakeASR
from robo_server.pipeline.llm import FakeLLM
from robo_server.pipeline.tts import FakeTTS
from robo_server.session import Session, State

from .conftest import silence, tone

HELLO = {"type": "hello", "version": 1, "transport": "websocket",
         "audio_params": {"format": "opus", "sample_rate": 16000, "channels": 1, "frame_duration": 60}}


def _frames(pcm):
    enc = OpusEncoder(16000, 1, 60)
    return enc.feed(pcm) + enc.flush()


async def _speaking_session(settings, mode):
    sent = []

    async def send_json(m):
        sent.append(m)

    async def send_bytes(b):
        pass

    long_reply = "Toto je dlhá odpoveď o dinosauroch. " * 6
    s = Session(settings, FakeASR("Povedz mi o dinosauroch."), FakeLLM(long_reply),
                FakeTTS(24000, ms_per_char=20), send_json, send_bytes, pace_audio=True)
    import json
    await s.on_text(json.dumps(HELLO))
    await s.on_text(json.dumps({"type": "listen", "state": "start", "mode": mode}))
    for f in _frames(tone(900) + silence(1200)):
        await s.on_binary(f)
    for _ in range(200):  # počkáme, kým začne hovoriť
        if s.state == State.SPEAKING:
            break
        await asyncio.sleep(0.01)
    assert s.state == State.SPEAKING
    return s, sent


async def test_device_abort_stops_speaking_and_sends_tts_stop(settings):
    s, sent = await _speaking_session(settings, "auto")
    await s.on_text('{"type":"abort","reason":"wake_word_detected"}')
    assert s.state == State.IDLE
    assert sent[-1]["type"] == "tts" and sent[-1]["state"] == "stop"
    assert s._turn_task.done()


async def test_barge_in_in_realtime_mode(settings):
    s, sent = await _speaking_session(settings, "realtime")
    for f in _frames(tone(600)):  # dieťa začne hovoriť počas odpovede
        await s.on_binary(f)
    assert s.barge_ins == 1
    assert s.state == State.LISTENING
    assert any(m.get("type") == "tts" and m.get("state") == "stop" for m in sent)
    assert len(s._pcm) > 0  # začiatok novej otázky sa nestratil
    await s.close()


async def test_no_barge_in_without_realtime(settings):
    s, sent = await _speaking_session(settings, "auto")
    for f in _frames(tone(600)):
        await s.on_binary(f)
    assert s.barge_ins == 0 and s.state == State.SPEAKING
    await s.close()


async def test_echo_level_audio_does_not_interrupt(settings):
    s, _ = await _speaking_session(settings, "realtime")
    for f in _frames(tone(600, amp=200)):  # tichý zvyšok ozveny pod prahom
        await s.on_binary(f)
    assert s.barge_ins == 0 and s.state == State.SPEAKING
    await s.close()
