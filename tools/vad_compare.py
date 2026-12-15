#!/usr/bin/env python3
"""Porovná energetický VAD a Silero VAD na nahrávkach (pre kapitolu Vyhodnotenie).

Pre každý WAV (16 kHz mono) a každý detektor vypíše, v ktorom čase by server
ukončil otázku. Nahrávka by mala obsahovať celú otázku + aspoň 1–2 s ticha.
Ak detektor ukončí otázku skôr, než dieťa dohovorí (porovnaj s ručne
označeným koncom reči), ide o predčasné useknutie.

    python tools/vad_compare.py --silence-ms 400 600 800 nahravky/*.wav
"""

from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from robo_server.audio.vad import EnergyEndpointer, SileroEndpointer  # noqa: E402

FRAME_MS = 60


def end_time_ms(vad, pcm: bytes, rate: int) -> int | None:
    step = rate * FRAME_MS // 1000 * 2
    t = 0
    for i in range(0, len(pcm), step):
        t += FRAME_MS
        if vad.feed(pcm[i:i + step]).utterance_ended:
            return t
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav", nargs="+", type=Path)
    ap.add_argument("--silence-ms", type=int, nargs="+", default=[800])
    ap.add_argument("--energy-threshold", type=float, default=500.0)
    ap.add_argument("--silero-model", default="server/models/silero_vad.onnx")
    a = ap.parse_args()
    print("subor\tticho_ms\tenergy_koniec_ms\tsilero_koniec_ms\tdlzka_ms")
    for path in a.wav:
        with wave.open(str(path), "rb") as w:
            rate = w.getframerate()
            pcm = w.readframes(w.getnframes())
        dur = len(pcm) // 2 * 1000 // rate
        for sil in a.silence_ms:
            e = end_time_ms(EnergyEndpointer(rate, a.energy_threshold, sil, max_utterance_s=60), pcm, rate)
            try:
                s = end_time_ms(SileroEndpointer(a.silero_model, rate, silence_ms=sil, max_utterance_s=60),
                                pcm, rate)
            except Exception as ex:  # chýba model / onnxruntime
                s = f"n/a ({type(ex).__name__})"
            print(f"{path.name}\t{sil}\t{e}\t{s}\t{dur}")


if __name__ == "__main__":
    main()
