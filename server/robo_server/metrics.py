"""Meranie latencie jednotlivých krokov konverzačnej otočky (podklad pre H1 / NFR-01).

Každá otočka sa zapíše ako jeden riadok JSONL. Neukladá sa obsah konverzácie,
iba časy a dĺžky (súlad s NFR-03/NFR-04).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field


def now_ms() -> float:
    return time.perf_counter() * 1000.0


@dataclass
class TurnMetrics:
    session_id: str
    turn: int
    t_speech_end: float = 0.0  # server rozhodol, že otázka skončila (VAD/listen stop)
    t_asr_done: float = 0.0
    t_llm_first_token: float = 0.0
    t_first_sentence: float = 0.0
    t_tts_first_audio: float = 0.0  # prvý Opus rámec odoslaný zariadeniu
    t_done: float = 0.0
    audio_in_ms: int = 0
    transcript_chars: int = 0
    reply_chars: int = 0
    sentences: int = 0
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def summary(self) -> dict:
        base = self.t_speech_end
        def rel(t: float) -> float | None:
            return round(t - base, 1) if t else None
        return {
            "session_id": self.session_id,
            "turn": self.turn,
            "asr_ms": rel(self.t_asr_done),
            "llm_first_token_ms": rel(self.t_llm_first_token),
            "first_sentence_ms": rel(self.t_first_sentence),
            "first_audio_ms": rel(self.t_tts_first_audio),  # = end-to-end latencia podľa NFR-01
            "total_ms": rel(self.t_done),
            "audio_in_ms": self.audio_in_ms,
            "transcript_chars": self.transcript_chars,
            "reply_chars": self.reply_chars,
            "sentences": self.sentences,
            "error": self.error,
            "ts": time.time(),
            **self.extra,
        }


class MetricsSink:
    def __init__(self, path: str | None):
        self.path = path

    @property
    def events_path(self) -> str | None:
        """Udalosti mimo otočiek (napr. prebudenie) – vedľa ``turns.jsonl`` ako ``events.jsonl``."""
        return os.path.join(os.path.dirname(self.path) or ".", "events.jsonl") if self.path else None

    def event(self, kind: str, **fields) -> dict:
        e = {"ts": round(time.time(), 3), "event": kind, **fields}
        if p := self.events_path:
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        return e

    def write(self, m: TurnMetrics) -> dict:
        s = m.summary()
        if self.path:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        return s
