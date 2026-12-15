"""Správy WebSocket protokolu firmvéru XiaoZhi ESP32.

Zdroj: docs/websocket.md v repozitári https://github.com/78/xiaozhi-esp32
(stav k 12/2026). Podporujeme binárny protokol verzie 1 (holé Opus rámce),
ktorý je predvolený vo firmvéri. Verzie 2 a 3 sú rozpoznané, ale hlavička
sa iba odstráni (pozri :func:`unwrap_binary`).
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AudioParams:
    format: str = "opus"
    sample_rate: int = 16000
    channels: int = 1
    frame_duration: int = 60

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "AudioParams":
        d = d or {}
        return cls(
            format=d.get("format", "opus"),
            sample_rate=int(d.get("sample_rate", 16000)),
            channels=int(d.get("channels", 1)),
            frame_duration=int(d.get("frame_duration", 60)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "frame_duration": self.frame_duration,
        }


@dataclass
class DeviceHello:
    version: int = 1
    transport: str = "websocket"
    audio_params: AudioParams = field(default_factory=AudioParams)
    features: dict[str, Any] = field(default_factory=dict)


class ProtocolError(ValueError):
    pass


def parse_json(text: str) -> dict[str, Any]:
    try:
        msg = json.loads(text)
    except json.JSONDecodeError as e:  # pragma: no cover - triviálne
        raise ProtocolError(f"neplatný JSON: {e}") from e
    if not isinstance(msg, dict) or "type" not in msg:
        raise ProtocolError("správa nemá pole 'type'")
    return msg


def parse_hello(msg: dict[str, Any]) -> DeviceHello:
    if msg.get("type") != "hello":
        raise ProtocolError("očakávaná správa 'hello'")
    return DeviceHello(
        version=int(msg.get("version", 1)),
        transport=msg.get("transport", "websocket"),
        audio_params=AudioParams.from_dict(msg.get("audio_params")),
        features=msg.get("features") or {},
    )


# ---------------------------------------------------------------------------
# Server -> zariadenie
# ---------------------------------------------------------------------------

def server_hello(session_id: str, audio: AudioParams) -> dict[str, Any]:
    return {
        "type": "hello",
        "transport": "websocket",
        "session_id": session_id,
        "audio_params": audio.to_dict(),
    }


def stt(session_id: str, text: str) -> dict[str, Any]:
    return {"session_id": session_id, "type": "stt", "text": text}


def llm_emotion(session_id: str, emotion: str, emoji: str) -> dict[str, Any]:
    return {"session_id": session_id, "type": "llm", "emotion": emotion, "text": emoji}


def tts_state(session_id: str, state: str, text: str | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {"session_id": session_id, "type": "tts", "state": state}
    if text is not None:
        msg["text"] = text
    return msg


def alert(session_id: str, status: str, message: str, emotion: str = "neutral") -> dict[str, Any]:
    return {
        "session_id": session_id,
        "type": "alert",
        "status": status,
        "message": message,
        "emotion": emotion,
    }


# ---------------------------------------------------------------------------
# Binárne rámce
# ---------------------------------------------------------------------------

_BP2 = struct.Struct(">HHIII")  # version, type, reserved, timestamp, payload_size
_BP3 = struct.Struct(">BBH")  # type, reserved, payload_size


def unwrap_binary(data: bytes, protocol_version: int) -> bytes | None:
    """Vráti Opus payload z binárneho rámca, alebo ``None`` ak rámec nenesie audio.

    Firmvér plní hlavičky v2/v3 v sieťovom poradí bajtov (htons/htonl).
    """
    if protocol_version == 2:
        if len(data) < _BP2.size:
            return None
        _ver, typ, _res, _ts, size = _BP2.unpack_from(data)
        return data[_BP2.size:_BP2.size + size] if typ == 0 else None
    if protocol_version == 3:
        if len(data) < _BP3.size:
            return None
        typ, _res, size = _BP3.unpack_from(data)
        return data[_BP3.size:_BP3.size + size] if typ == 0 else None
    return data


def wrap_binary(opus: bytes, protocol_version: int, timestamp_ms: int = 0) -> bytes:
    if protocol_version == 2:
        return _BP2.pack(2, 0, 0, timestamp_ms & 0xFFFFFFFF, len(opus)) + opus
    if protocol_version == 3:
        return _BP3.pack(0, 0, len(opus)) + opus
    return opus
