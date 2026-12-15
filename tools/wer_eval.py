#!/usr/bin/env python3
"""Meranie chybovosti slov (WER) poskytovateľov ASR na sade nahrávok.

Vstup: priečinok s pármi ``nazov.wav`` (16 kHz mono) a ``nazov.txt`` (ručný prepis).
Pre každý súbor zavolá ASR podľa konfigurácie ``ROBO_*`` (rovnako ako server)
a vypočíta WER = (S + D + I) / N na úrovni slov po normalizácii
(malé písmená, bez interpunkcie). Diakritiku ponechávame – v slovenčine mení význam.

    cd server
    ROBO_ASR_PROVIDER=openai python ../tools/wer_eval.py ../data/otazky_deti/
    ROBO_ASR_PROVIDER=local  python ../tools/wer_eval.py ../data/otazky_deti/ --out local.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from pathlib import Path

from robo_server.audio.codec import wav_to_pcm
from robo_server.config import get_settings
from robo_server.pipeline.asr import build_asr

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> list[str]:
    return _PUNCT.sub(" ", text.lower()).split()


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    """Levenshteinova vzdialenosť na úrovni slov (substitúcie, vymazania, vloženia)."""
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1]


def wer(ref: str, hyp: str) -> tuple[int, int]:
    r, h = normalize(ref), normalize(hyp)
    return edit_distance(r, h), len(r)


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--delay", type=float, default=0.0, help="pauza medzi volaniami (free tier)")
    a = ap.parse_args()
    s = get_settings()
    asr = build_asr(s)
    errs = words = 0
    rows = []
    for wav in sorted(a.folder.glob("*.wav")):
        ref_path = wav.with_suffix(".txt")
        if not ref_path.exists():
            print(f"preskakujem {wav.name}: chýba {ref_path.name}")
            continue
        pcm, rate = wav_to_pcm(wav.read_bytes())
        t0 = time.perf_counter()
        hyp = await asr.transcribe(pcm, rate)
        ms = (time.perf_counter() - t0) * 1000
        e, n = wer(ref_path.read_text(encoding="utf-8"), hyp)
        errs, words = errs + e, words + n
        row = {"file": wav.name, "ref": ref_path.read_text(encoding="utf-8").strip(), "hyp": hyp,
               "errors": e, "words": n, "wer": round(e / max(n, 1), 3), "asr_ms": round(ms)}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
        if a.delay:
            await asyncio.sleep(a.delay)
    total = errs / max(words, 1)
    print(f"\nprovider={s.asr_provider} model={s.asr_model if s.asr_provider != 'local' else s.local_whisper_model}"
          f"  súborov={len(rows)}  WER (celkový)={total:.1%}")
    if a.out:
        with a.out.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
