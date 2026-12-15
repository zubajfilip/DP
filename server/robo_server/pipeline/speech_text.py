"""Poistka pred TTS: z vety odstráni to, čo sa nemá čítať nahlas.

Prompt (sekcia FORMÁT VÝSTUPU) modelu formátovanie zakazuje, ale model ho občas aj tak
použije. Bez tejto poistky by TTS prečítalo „hviezdička usmeje sa hviezdička“ alebo emotikon.
Emócie sa na zariadení zobrazujú zvlášť správou ``llm`` (displej), nie hlasom.

Pravidlá (zámerne jednoduché a predvídateľné):
- ``[…]`` a ``*…*`` – scénické poznámky a „roleplay“ akcie (``*usmeje sa*``, ``[smiech]``) sa vynechajú celé,
- ``**…**``, ``__…__``, ``` `…` ``` – zvýraznenie: ponechá sa text bez značiek,
- emotikony a piktogramy sa vynechajú (okrem ° a podobných znakov, ktoré sa čítajú),
- značky Markdownu na začiatku riadku (nadpis, odrážka, číslovanie) sa vynechajú.
"""

from __future__ import annotations

import re
import unicodedata

_BRACKETS = re.compile(r"\[[^\]\n]{0,60}\]")
_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_STAR_ACTION = re.compile(r"(?<!\*)\*(?!\s)[^*\n]{1,60}?(?<!\s)\*(?!\*)")
_CODE = re.compile(r"`+([^`]*)`+")
_LINE_MARK = re.compile(r"(?m)^\s*(#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)")
_KEEP_SYMBOLS = set("°%§€$")


def _drop_pictographs(text: str) -> str:
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in _KEEP_SYMBOLS:
            out.append(ch)
        elif cat == "So" or cat == "Cs" or ch in ("‍", "️", "︎") or 0x1F3FB <= ord(ch) <= 0x1F3FF:
            continue
        else:
            out.append(ch)
    return "".join(out)


def speakable(text: str) -> str:
    t = _BRACKETS.sub(" ", text)
    t = _BOLD.sub(r"\2", t)
    t = _STAR_ACTION.sub(" ", t)
    t = t.replace("*", " ")
    t = _CODE.sub(r"\1", t)
    t = _LINE_MARK.sub("", t)
    t = _drop_pictographs(t)
    t = re.sub(r"\s+([,.!?…])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()
