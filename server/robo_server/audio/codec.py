"""Kódovanie a dekódovanie Opus rámcov a pomocné funkcie pre PCM.

Zariadenie XiaoZhi posiela 16 kHz mono Opus rámce (60 ms) a prijíma Opus
rámce s parametrami, ktoré server oznámi v správe ``hello``.
Interne pracujeme so 16-bit little-endian PCM (``bytes``).
"""

from __future__ import annotations

import io
import wave

import numpy as np
import opuslib


class OpusDecoder:
    def __init__(self, sample_rate: int = 16000, channels: int = 1, frame_duration_ms: int = 60):
        self.sample_rate = sample_rate
        self.channels = channels
        self.frame_size = sample_rate * frame_duration_ms // 1000
        self._dec = opuslib.Decoder(sample_rate, channels)

    def decode(self, packet: bytes) -> bytes:
        # Opus povoľuje rámce až do 120 ms, preto dekódujeme s rezervou.
        max_frame = self.sample_rate * 120 // 1000
        return self._dec.decode(packet, max_frame)


class OpusEncoder:
    """Rozdelí PCM na rámce pevnej dĺžky a zakóduje ich do Opus paketov."""

    def __init__(self, sample_rate: int = 24000, channels: int = 1, frame_duration_ms: int = 60):
        self.sample_rate = sample_rate
        self.channels = channels
        self.frame_size = sample_rate * frame_duration_ms // 1000
        self.frame_bytes = self.frame_size * 2 * channels
        self._enc = opuslib.Encoder(sample_rate, channels, opuslib.APPLICATION_VOIP)
        self._buf = bytearray()

    def feed(self, pcm: bytes) -> list[bytes]:
        """Pridá PCM a vráti všetky kompletné zakódované rámce."""
        self._buf.extend(pcm)
        out = []
        while len(self._buf) >= self.frame_bytes:
            chunk = bytes(self._buf[: self.frame_bytes])
            del self._buf[: self.frame_bytes]
            out.append(self._enc.encode(chunk, self.frame_size))
        return out

    def flush(self) -> list[bytes]:
        """Doplní posledný neúplný rámec tichom a zakóduje ho."""
        if not self._buf:
            return []
        pad = self.frame_bytes - len(self._buf)
        self._buf.extend(b"\x00" * pad)
        return self.feed(b"")


def rms(pcm: bytes) -> float:
    if not pcm:
        return 0.0
    a = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    return float(np.sqrt(np.mean(a * a)))


def pcm_to_wav(pcm: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_to_pcm(data: bytes) -> tuple[bytes, int]:
    with wave.open(io.BytesIO(data), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError("očakáva sa 16-bit mono WAV")
        return w.readframes(w.getnframes()), w.getframerate()


def resample(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Jednoduché lineárne prevzorkovanie (stačí pre reč; nie je to hi-fi)."""
    if src_rate == dst_rate or not pcm:
        return pcm
    a = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    n_out = int(round(len(a) * dst_rate / src_rate))
    x_old = np.linspace(0.0, 1.0, num=len(a), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    out = np.interp(x_new, x_old, a)
    return np.clip(out, -32768, 32767).astype("<i2").tobytes()
