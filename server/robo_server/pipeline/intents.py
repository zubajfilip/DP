"""Pevné hlasové príkazy, ktoré sa vybavia bez jazykového modelu (zatiaľ hlasitosť).

Deterministické pravidlá sú rýchlejšie a bezpečnejšie než voľné volanie nástrojov
modelom: dieťa môže meniť iba to, čo tu výslovne povolíme, a rodič určí rozsah.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

_LOUDER = re.compile(r"\b(hlasnejšie|hlasnejsie|nahlas|pridaj\s+(hlasitosť|hlasitost|zvuk)|"
                     r"zvýš\s+(hlasitosť|hlasitost|zvuk)|viac\s+nahlas|nepočujem\s+ťa|nepocujem\s+ta)\b",
                     re.IGNORECASE)
_QUIETER = re.compile(r"\b(tichšie|tichsie|potichu|potichšie|stíš|stis|stíšiť|uber\s+(hlasitosť|hlasitost|zvuk)|"
                      r"zníž\s+(hlasitosť|hlasitost|zvuk)|príliš\s+nahlas|moc\s+nahlas)\b",
                      re.IGNORECASE)
_SET = re.compile(r"\bhlasitos[tť]\s+(na\s+)?(\d{1,3})\b", re.IGNORECASE)

# Krátke povely, nie otázky typu „Prečo lev reve tak nahlas?“ – tie patria modelu.
_MAX_WORDS = 6
_QUESTION = re.compile(r"^\s*(prečo|preco|ako|čo|co|kto|kde|kedy|koľko|kolko|aký|aky|aká|aka|aké|ake|ktor)",
                       re.IGNORECASE)


@dataclass
class VolumeIntent:
    action: Literal["up", "down", "set"]
    value: int = 0


def detect_volume_intent(text: str) -> VolumeIntent | None:
    t = text.strip()
    if not t or len(t.split()) > _MAX_WORDS or _QUESTION.search(t):
        return None
    if m := _SET.search(t):
        return VolumeIntent("set", int(m.group(2)))
    if _QUIETER.search(t):  # „príliš nahlas“ = stíšiť, preto pred _LOUDER
        return VolumeIntent("down")
    if _LOUDER.search(t):
        return VolumeIntent("up")
    return None


def new_volume(current: int, intent: VolumeIntent, step: int, vmin: int, vmax: int) -> int:
    if intent.action == "set":
        v = intent.value
    elif intent.action == "up":
        v = current + step
    else:
        v = current - step
    return max(vmin, min(vmax, v))


# „no“ a „aha“ zámerne nie: „No.“ je v slovenčine bežné „áno“.
_FILLER = re.compile(r"^(e+h?m*|h+m+|m+h?m*|a+|e+|ö+|ehm+|hmm+)$", re.IGNORECASE)


def is_unintelligible(text: str) -> bool:
    """Prepis obsahuje iba vatové zvuky alebo menej ako dve písmená – nemá zmysel volať LLM."""
    words = re.findall(r"\w+", text)
    if sum(len(w) for w in words) < 2:
        return True
    return all(_FILLER.match(w) for w in words)
