#!/usr/bin/env python3
"""Zostaví slovenský „bag of hallucinations“ pre ``ROBO_ASR_HALLUCINATION_PHRASES_PATH``.

Postup podľa Barański et al. 2025 (arXiv:2501.11378, sekcia o BoH): ASR sa spustí nad
nahrávkami **bez reči** (hluk domácnosti, hudba, TV bez slov, ticho, zvuky zvierat…) a ako
halucinácie sa ponechajú výstupy, ktoré sa opakujú aspoň ``--min-count``-krát.
Výsledok treba ručne prejsť – nesmú v ňom zostať frázy, ktoré dieťa reálne povie.

    cd server
    ROBO_ASR_PROVIDER=openai ROBO_ASR_BASE_URL=https://api.groq.com/openai/v1 ... \\
      python ../tools/build_hallucination_list.py ../data/bez_reci/*.wav --out boh_sk.txt
"""

from __future__ import annotations

import argparse
import asyncio
import wave
from collections import Counter
from pathlib import Path

from robo_server.config import get_settings
from robo_server.pipeline.asr import build_asr
from robo_server.pipeline.hallucinations import _norm, deloop


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-count", type=int, default=3)
    a = ap.parse_args()

    asr = build_asr(get_settings())
    counts: Counter[str] = Counter()
    empty = 0
    for p in a.wav:
        with wave.open(str(p), "rb") as w:
            pcm, rate = w.readframes(w.getnframes()), w.getframerate()
        text = _norm(deloop(await asr.transcribe(pcm, rate)))
        if text:
            counts[text] += 1
        else:
            empty += 1
        print(f"{p.name}: {text!r}")
    n = len(a.wav)
    print(f"\n{n} nahrávok bez reči, {n - empty} s nejakým textom ({(n - empty) / max(n, 1):.0%})")
    keep = [(t, c) for t, c in counts.most_common() if c >= a.min_count]
    lines = ["# vygenerované tools/build_hallucination_list.py – PREJSŤ RUČNE",
             *[f"{t}  # {c}x" .split("  #")[0] for t, c in keep]]
    a.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for t, c in keep:
        print(f"{c:4d}x  {t}")


if __name__ == "__main__":
    asyncio.run(main())
