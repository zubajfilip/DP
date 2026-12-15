"""Jednoduchý energetický detektor konca výpovede (endpointing).

Vo firmvéri XiaoZhi v režime ``listen mode=auto`` zariadenie streamuje audio
a o konci otázky rozhoduje server. Tento detektor je zámerne jednoduchý
(prah RMS + dĺžka ticha). Pre DP je vhodné ho porovnať so Silero VAD alebo
WebRTC VAD – pozri TODO.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from .codec import rms


@dataclass
class VadResult:
    speech_started: bool
    utterance_ended: bool


class EnergyEndpointer:
    def __init__(
        self,
        sample_rate: int = 16000,
        threshold: float = 500.0,
        silence_ms: int = 800,
        min_speech_ms: int = 300,
        max_utterance_s: float = 10.0,
    ):
        self.sample_rate = sample_rate
        self.threshold = threshold
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self.max_utterance_ms = int(max_utterance_s * 1000)
        self.reset()

    def reset(self) -> None:
        self.speech_ms = 0
        self.silence_run_ms = 0
        self.total_ms = 0
        self.started = False

    def feed(self, pcm: bytes) -> VadResult:
        dur_ms = int(len(pcm) / 2 / self.sample_rate * 1000)
        self.total_ms += dur_ms
        voiced = rms(pcm) >= self.threshold
        if voiced:
            self.speech_ms += dur_ms
            self.silence_run_ms = 0
            if self.speech_ms >= self.min_speech_ms:
                self.started = True
        else:
            self.silence_run_ms += dur_ms
        ended = (self.started and self.silence_run_ms >= self.silence_ms) or (
            self.total_ms >= self.max_utterance_ms
        )
        return VadResult(speech_started=self.started, utterance_ended=ended)
