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


class SileroEndpointer:
    """Endpointer nad neurónovým detektorom Silero VAD (ONNX, bez PyTorch).

    Model: ``silero_vad.onnx`` z https://github.com/snakers4/silero-vad (MIT),
    stiahnuť do ``models/``. Rozhranie je rovnaké ako :class:`EnergyEndpointer`,
    takže ich možno v experimente priamo porovnať. Model spracúva okná
    512 vzoriek (32 ms pri 16 kHz) s 64 vzorkami kontextu z predchádzajúceho okna
    (podľa referenčnej implementácie ``OnnxWrapper`` v repozitári Silero).
    """

    WINDOW = 512
    CONTEXT = 64

    def __init__(
        self,
        model_path: str,
        sample_rate: int = 16000,
        threshold: float = 0.5,
        silence_ms: int = 800,
        min_speech_ms: int = 300,
        max_utterance_s: float = 10.0,
    ):
        import numpy as np
        import onnxruntime as ort  # voliteľná závislosť (.[local])

        if sample_rate != 16000:
            raise ValueError("SileroEndpointer podporuje iba 16 kHz")
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._np = np
        self._sess = ort.InferenceSession(model_path, sess_options=opts,
                                          providers=["CPUExecutionProvider"])
        self.sample_rate = sample_rate
        self.threshold = threshold
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self.max_utterance_ms = int(max_utterance_s * 1000)
        self.reset()

    def reset(self) -> None:
        np = self._np
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, self.CONTEXT), dtype=np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self.speech_ms = 0
        self.silence_run_ms = 0
        self.total_ms = 0
        self.started = False
        self.last_prob = 0.0

    def _prob(self, window) -> float:
        np = self._np
        x = np.concatenate([self._context, window[None, :]], axis=1)
        out, self._state = self._sess.run(
            None, {"input": x, "state": self._state, "sr": np.array(self.sample_rate, dtype=np.int64)}
        )
        self._context = x[:, -self.CONTEXT:]
        return float(out[0][0])

    def feed(self, pcm: bytes) -> VadResult:
        np = self._np
        self._buf = np.concatenate([self._buf, np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0])
        win_ms = self.WINDOW * 1000 // self.sample_rate
        while len(self._buf) >= self.WINDOW:
            w, self._buf = self._buf[: self.WINDOW], self._buf[self.WINDOW:]
            p = self._prob(w)
            self.last_prob = p
            self.total_ms += win_ms
            if p >= self.threshold:
                self.speech_ms += win_ms
                self.silence_run_ms = 0
                if self.speech_ms >= self.min_speech_ms:
                    self.started = True
            else:
                self.silence_run_ms += win_ms
        ended = (self.started and self.silence_run_ms >= self.silence_ms) or (
            self.total_ms >= self.max_utterance_ms
        )
        return VadResult(speech_started=self.started, utterance_ended=ended)


def build_endpointer(settings, sample_rate: int = 16000):
    kw = dict(sample_rate=sample_rate, silence_ms=settings.vad_silence_ms,
              min_speech_ms=settings.vad_min_speech_ms, max_utterance_s=settings.max_utterance_s)
    if settings.vad_provider == "silero":
        return SileroEndpointer(settings.silero_model_path, threshold=settings.silero_threshold, **kw)
    return EnergyEndpointer(threshold=settings.vad_energy_threshold, **kw)
