"""Čistenie prepisu od typických halucinácií Whisperu.

Barański et al. (2025, arXiv:2501.11378) ukázali, že Whisper large-v3 na nahrávkach bez reči
vygeneroval text v ~40 % prípadov, že sa halucinácie sústreďujú do malého počtu opakujúcich sa
fráz a že najlepšie funguje kombinácia VAD + odstránenie slučiek (opakovaní) + odstránenie fráz
zo zoznamu („bag of hallucinations“). VAD už máme (ticho sa do ASR neposiela, D8);
tu sú zvyšné dva kroky.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from importlib import resources
from pathlib import Path

_WORD = re.compile(r"\w+", re.UNICODE)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return " ".join(_WORD.findall(text))


def deloop(text: str, max_repeats: int = 2) -> str:
    """Skráti slučky typu „a potom a potom a potom …“ na najviac ``max_repeats`` opakovaní."""
    words = text.split()
    for n in range(1, 6):  # dĺžka opakovaného úseku v slovách
        out: list[str] = []
        i = 0
        while i < len(words):
            chunk = words[i:i + n]
            reps = 1
            while words[i + reps * n:i + (reps + 1) * n] == chunk and len(chunk) == n:
                reps += 1
            keep = min(reps, max_repeats) if reps > max_repeats else reps
            for _ in range(keep):
                out.extend(chunk)
            i += reps * n
        words = out
    return " ".join(words)


@lru_cache
def load_phrases(path: str = "") -> tuple[str, ...]:
    if path:
        raw = Path(path).read_text(encoding="utf-8")
    else:
        raw = resources.files("robo_server.data").joinpath("hallucinations.txt").read_text(encoding="utf-8")
    phrases = [_norm(l) for l in raw.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return tuple(p for p in phrases if p)


def clean_transcript(text: str, phrases: tuple[str, ...]) -> str:
    """Vráti prepis bez slučiek; ak po odstránení známych fráz nezostane nič, vráti ''."""
    text = deloop(text.strip())
    rest = _norm(text)
    for p in sorted(phrases, key=len, reverse=True):
        rest = re.sub(rf"\b{re.escape(p)}\b", " ", rest)
    if not _WORD.search(rest):
        return ""
    return text
