#!/usr/bin/env python3
"""Vygeneruje ukážky slovenskej reči pre porovnávací posluch TTS poskytovateľov.

    cd server
    ROBO_TTS_PROVIDER=piper  python ../tools/tts_samples.py --out ../ukazky/piper
    ROBO_TTS_PROVIDER=gemini python ../tools/tts_samples.py --out ../ukazky/gemini

Vety sú typické odpovede asistenta (otázka na dieťa, číslovky, dlhšie súvetie,
slová s mäkkými spoluhláskami a dĺžňami), aby bolo počuť prozódiu aj výslovnosť.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

from robo_server.audio.codec import pcm_to_wav
from robo_server.config import get_settings
from robo_server.pipeline.tts import build_tts

SENTENCES = [
    "Ahoj! Ja som Robo. Na čo sa ma chceš dnes opýtať?",
    "To je výborná otázka. Čo myslíš ty, prečo je obloha modrá?",
    "Slnko je hviezda a je od Zeme vzdialené asi stopäťdesiat miliónov kilometrov.",
    "Ďateľ ťuká do stromu, lebo hľadá chrobáčiky, ktoré sa schovávajú pod kôrou.",
    "To presne neviem, skús sa opýtať mamičky alebo ocka.",
    "Ja som počítačový program, nie živá bytosť, ale rád sa s tebou porozprávam.",
]


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    s = get_settings()
    tts = build_tts(s)
    a.out.mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(SENTENCES, 1):
        t0 = time.perf_counter()
        first = None
        pcm = bytearray()
        async for chunk in tts.synthesize(text):
            if first is None:
                first = (time.perf_counter() - t0) * 1000
            pcm += chunk
        total = (time.perf_counter() - t0) * 1000
        path = a.out / f"{i:02d}.wav"
        path.write_bytes(pcm_to_wav(bytes(pcm), tts.sample_rate))
        print(f"{path}  prvý zvuk {first or 0:.0f} ms, spolu {total:.0f} ms, "
              f"dĺžka {len(pcm) / 2 / tts.sample_rate:.1f} s  | {text}")


if __name__ == "__main__":
    asyncio.run(main())
