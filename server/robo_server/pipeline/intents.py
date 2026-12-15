"""Pevné hlasové príkazy, ktoré sa vybavia bez jazykového modelu (zatiaľ hlasitosť).

Deterministické pravidlá sú rýchlejšie a bezpečnejšie než voľné volanie nástrojov
modelom: dieťa môže meniť iba to, čo tu výslovne povolíme, a rodič určí rozsah.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

def normalize(text: str) -> str:
    """Zjednotí výslovnosť, ktorú deti 5–8 rokov ešte nemajú ustálenú.

    Odstráni diakritiku (š→s, č→c, ž→z – zároveň pokryje sigmatizmus a prepis bez mäkčeňov)
    a nahradí r→l (rotacizmus). Sykavky a R/L patria k hláskam, ktoré si deti osvojujú najneskôr
    a ich chybná výslovnosť je najčastejšia dyslália (Hollá 2015). Vzory nižšie sú preto
    písané už v tejto zjednotenej podobe.
    """
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.replace("r", "l")


_VOL = r"(hlasitost|zvuk)"
_LOUDER = re.compile(r"\b(hlasnej\w*|nahlas|pli?daj\s+" + _VOL + r"|zvys\w*\s+" + _VOL + r"|"
                     r"viac\s+nahlas|nepocujem(\s+ta)?)\b")
_QUIETER = re.compile(r"\b(ti(c?h)?s+ie|potichu|poti(c?h)?s+ie|stis\w*|ubel\s+" + _VOL + r"|"
                      r"zniz\w*\s+" + _VOL + r"|pl?ilis\s+nahlas|moc\s+nahlas|velmi\s+nahlas)\b")
_SET = re.compile(r"\bhlasitost\s+(na\s+)?(\d{1,3})\b")

# Krátke povely, nie otázky typu „Prečo lev reve tak nahlas?“ – tie patria modelu.
_MAX_WORDS = 6
_QUESTION = re.compile(r"^\s*(pleco|ako|co|kto|kde|kedy|kolko|aky|aka|ake|ktol)\b")


@dataclass
class VolumeIntent:
    action: Literal["up", "down", "set"]
    value: int = 0


def detect_volume_intent(text: str) -> VolumeIntent | None:
    t = normalize(text.strip())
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
