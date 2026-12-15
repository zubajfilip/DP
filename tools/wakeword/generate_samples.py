#!/usr/bin/env python3
"""Syntetické pozitívne nahrávky prebúdzacieho slova (napr. „Ahoj Mimi“) na tréning.

Prístup podľa microWakeWord / openWakeWord: model sa trénuje hlavne na syntetickej
reči z TTS s augmentáciou a dopĺňa sa skutočnými nahrávkami detí. Skript:
  1. vysloví varianty frázy (aj „detské“ skomoleniny: skrátené, natiahnuté, bez h),
  2. každý variant prevzorkuje s niekoľkými faktormi – vyšší tón a rýchlejšie tempo
     sa približujú detskému hlasu (jednoduchá augmentácia, nie skutočná konverzia hlasu),
  3. uloží 16 kHz mono WAV (formát, ktorý očakávajú ESP-SR aj microWakeWord).

    cd server
    ROBO_TTS_PROVIDER=gemini python ../tools/wakeword/generate_samples.py --out ../ww/ahoj_mimi
    ROBO_TTS_PROVIDER=piper  python ../tools/wakeword/generate_samples.py --out ../ww/ahoj_mimi
    ROBO_TTS_PROVIDER=piper  python ../tools/wakeword/generate_samples.py --negatives --out ../ww/negativy

Pri Gemini TTS sa oplatí prejsť viacero hlasov (``--voices Kore,Puck,Leda,...``),
pri ElevenLabs viacero ``voice_id``. Viac rôznych hlasov = robustnejší model.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import numpy as np

from robo_server.audio.codec import pcm_to_wav, resample
from robo_server.config import get_settings
from robo_server.pipeline.tts import build_tts

# Varianty zámerne pokrývajú to, ako frázu vyslovia malé deti: bez „h“, so zdvojením,
# natiahnuté, so zmeneným prízvukom. „Ahoj Mimi“ neobsahuje R, L ani sykavky – tie
# deti osvojujú najneskôr a sú najčastejšie chybne vyslovované (Hollá 2015, MPC Bratislava).
VARIANTS = [
    "Ahoj Mimi", "Ahoj, Mimi!", "Ahoj Mimi?", "Ahooj Mimi", "Ahoj Mimiii",
    "Aoj Mimi", "Hoj Mimi", "Ahoj Mimí", "Ahoj Mimka", "Ahojky Mimi",
]

# Ťažké negatívy: frázy, ktoré znejú podobne, ale zariadenie na ne reagovať NESMIE.
# openWakeWord pridáva do tréningu foneticky podobné „adversarial“ frázy (napr. „hey jealous“
# pri „hey jarvis“, docs/models/hey_jarvis.md). Pre „Ahoj Mimi“ je najväčšie riziko
# „Ahoj mami“ – dieťa ho doma hovorí denne.
HARD_NEGATIVES = [
    "Ahoj mami", "Ahoj mama", "Ahoj, mami!", "Ahoj Mimo", "Ahoj Miro", "Ahoj Miki",
    "Ahoj Mima", "Ahoj Mini", "Ahoj Nini", "Ahoj Timi", "Ahoj ty", "Mimi", "Mami",
    "Ahoj", "Ahojte", "No ahoj mami", "Ahoj mamina", "A hoj mi mi",
]

# Faktory > 1 zvyšujú tón aj tempo (prehranie kratšieho signálu pri rovnakej frekvencii).
PITCH_FACTORS = [1.0, 1.12, 1.25, 1.4]


def pitch_tempo(pcm16k: bytes, factor: float) -> bytes:
    if factor == 1.0:
        return pcm16k
    # zmenšíme počet vzoriek a ponecháme 16 kHz -> vyšší tón, rýchlejšie tempo
    return resample(pcm16k, int(16000 * factor), 16000)


def normalize(pcm: bytes, peak: float = 0.9) -> bytes:
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    m = float(np.max(np.abs(x))) or 1.0
    return (x * (peak * 32767 / m)).astype("<i2").tobytes()


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variants", default="", help="vlastné varianty oddelené ';'")
    ap.add_argument("--voices", default="", help="Gemini: zoznam hlasov oddelených čiarkou")
    ap.add_argument("--negatives", action="store_true",
                    help="namiesto frázy vygeneruje ťažké negatívy (HARD_NEGATIVES) do --out")
    a = ap.parse_args()

    s = get_settings()
    default = HARD_NEGATIVES if a.negatives else VARIANTS
    variants = [v.strip() for v in a.variants.split(";") if v.strip()] or default
    voices = [v.strip() for v in a.voices.split(",") if v.strip()] or [""]
    a.out.mkdir(parents=True, exist_ok=True)
    n = 0
    for voice in voices:
        if voice:
            s = s.model_copy(update={"gemini_tts_voice": voice})
        tts = build_tts(s)
        for vi, text in enumerate(variants):
            pcm = b"".join([c async for c in tts.synthesize(text)])
            pcm16 = resample(pcm, tts.sample_rate, 16000)
            for f in PITCH_FACTORS:
                out = normalize(pitch_tempo(pcm16, f))
                name = f"{voice or s.tts_provider}_{vi:02d}_p{int(f * 100)}.wav"
                (a.out / name).write_bytes(pcm_to_wav(out, 16000))
                n += 1
    print(f"uložených {n} nahrávok do {a.out}")


if __name__ == "__main__":
    asyncio.run(main())
