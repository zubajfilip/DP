#!/usr/bin/env python3
"""Meranie chybovosti slov (WER) poskytovateľov ASR na sade nahrávok.

Vstup: priečinok s pármi ``nazov.wav`` (16 kHz mono) a ``nazov.txt`` (ručný prepis).
Pre každý súbor zavolá ASR podľa konfigurácie ``ROBO_*`` (rovnako ako server)
a vypočíta WER = (S + D + I) / N na úrovni slov po normalizácii
(malé písmená, bez interpunkcie). Diakritiku ponechávame – v slovenčine mení význam.

    cd server
    ROBO_ASR_PROVIDER=openai python ../tools/wer_eval.py ../data/otazky_deti/
    ROBO_ASR_PROVIDER=local  python ../tools/wer_eval.py ../data/otazky_deti/ --out local.jsonl

Vplyv hluku: ``--noise`` primieša ku každej nahrávke náhodný úsek záznamu domácich
zvukov (16-bit mono WAV) pri zadanom pomere signálu k šumu. Úsek určuje ``--seed``
a názov súboru, takže všetci poskytovatelia dostanú presne rovnaký zvuk.

    python ../tools/wer_eval.py ../data/otazky_deti/ --noise ../data/hluk.wav --snr 10
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import time
from pathlib import Path

import numpy as np

from robo_server.audio.codec import resample, wav_to_pcm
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


def speech_rms(x: np.ndarray, rate: int) -> float:
    """Efektívna hodnota reči bez páuz: iba 20 ms rámce do 30 dB pod najhlasnejším.

    Keby sa rátalo aj ticho okolo otázky, nahrávky s dlhším tichom by pri rovnakom
    SNR dostali slabší hluk a výsledky by sa nedali porovnať.
    """
    n = max(1, rate // 50)
    pad = np.pad(x, (0, -len(x) % n)).reshape(-1, n)
    power = (pad**2).mean(axis=1)
    peak = power.max(initial=0.0)
    if peak <= 0:
        return 0.0
    return math.sqrt(power[power >= peak / 1000].mean())


def mix_noise(pcm: bytes, noise: bytes, rate: int, snr_db: float, seed: str) -> bytes:
    """Primieša k reči hluk tak, aby pomer reči a hluku bol ``snr_db``."""
    speech = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    bg = np.frombuffer(noise, dtype="<i2").astype(np.float64)
    if len(bg) < len(speech):
        raise ValueError("záznam hluku je kratší ako nahrávka")
    start = random.Random(seed).randint(0, len(bg) - len(speech))
    bg = bg[start : start + len(speech)]
    s_rms, n_rms = speech_rms(speech, rate), math.sqrt((bg**2).mean()) if len(bg) else 0.0
    if s_rms == 0 or n_rms == 0:
        raise ValueError("nahrávka alebo vybraný úsek hluku je úplné ticho")
    out = speech + bg * (s_rms / n_rms / 10 ** (snr_db / 20))
    # Pri orezaní by vzniklo skreslenie navyše; stíšenie celku pomer SNR nemení.
    peak = np.abs(out).max()
    if peak > 32767:
        out *= 32767 / peak
    return np.round(out).astype("<i2").tobytes()


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--delay", type=float, default=0.0, help="pauza medzi volaniami (free tier)")
    ap.add_argument("--noise", type=Path, help="WAV so záznamom hluku")
    ap.add_argument("--snr", type=float, help="pomer signálu k šumu v dB (napr. 20, 10, 5)")
    ap.add_argument("--seed", type=int, default=0, help="výber úseku hluku")
    a = ap.parse_args()
    if (a.noise is None) != (a.snr is None):
        ap.error("--noise a --snr treba zadať spolu")
    noise, noise_rate = wav_to_pcm(a.noise.read_bytes()) if a.noise else (b"", 0)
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
        if a.noise:
            pcm = mix_noise(pcm, resample(noise, noise_rate, rate), rate, a.snr, f"{a.seed}:{wav.name}")
        t0 = time.perf_counter()
        hyp = await asr.transcribe(pcm, rate)
        ms = (time.perf_counter() - t0) * 1000
        e, n = wer(ref_path.read_text(encoding="utf-8"), hyp)
        errs, words = errs + e, words + n
        row = {"file": wav.name, "ref": ref_path.read_text(encoding="utf-8").strip(), "hyp": hyp,
               "errors": e, "words": n, "wer": round(e / max(n, 1), 3), "asr_ms": round(ms), "snr_db": a.snr}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
        if a.delay:
            await asyncio.sleep(a.delay)
    total = errs / max(words, 1)
    print(f"\nprovider={s.asr_provider} model={s.asr_model if s.asr_provider != 'local' else s.local_whisper_model}"
          f"  súborov={len(rows)}"
          f"  SNR={'bez hluku' if a.snr is None else f'{a.snr:g} dB'}  WER (celkový)={total:.1%}")
    if a.out:
        with a.out.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
