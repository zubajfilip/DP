import json

import pytest

from robo_server.protocol import xiaozhi as proto


def test_parse_hello_defaults():
    h = proto.parse_hello({"type": "hello", "version": 1, "transport": "websocket",
                           "audio_params": {"format": "opus", "sample_rate": 16000,
                                            "channels": 1, "frame_duration": 60}})
    assert h.version == 1
    assert h.audio_params.sample_rate == 16000
    assert h.audio_params.frame_duration == 60


def test_parse_json_requires_type():
    with pytest.raises(proto.ProtocolError):
        proto.parse_json(json.dumps({"foo": 1}))


def test_server_hello_shape():
    msg = proto.server_hello("abc", proto.AudioParams(sample_rate=24000))
    assert msg["type"] == "hello" and msg["transport"] == "websocket"
    assert msg["session_id"] == "abc"
    assert msg["audio_params"]["sample_rate"] == 24000


@pytest.mark.parametrize("version", [1, 2, 3])
def test_binary_roundtrip(version):
    payload = b"\x01\x02\x03opus"
    wrapped = proto.wrap_binary(payload, version, timestamp_ms=1234)
    assert proto.unwrap_binary(wrapped, version) == payload


def test_v2_header_is_big_endian():
    wrapped = proto.wrap_binary(b"xy", 2, timestamp_ms=1)
    # version=2 (uint16 BE), type=0, reserved=0, timestamp=1, size=2
    assert wrapped[:2] == b"\x00\x02"
    assert wrapped[-6:-2] == b"\x00\x00\x00\x02"


def test_v3_json_frame_is_not_audio():
    frame = bytes([1, 0, 0, 2]) + b"{}"
    assert proto.unwrap_binary(frame, 3) is None
