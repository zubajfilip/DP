"""Delenie streamu tokenov z LLM na vety, aby TTS mohlo začať skôr.

Toto je kľúčové pre latenciu (NFR-01): prvá veta sa syntetizuje, kým LLM
ešte generuje zvyšok odpovede.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

# koniec vety: . ! ? … nasledované medzerou/koncom; ignorujeme bežné skratky a čísla "1."
_END = re.compile(r"(?<!\b[A-ZÁČĎÉÍĽĹŇÓÔŔŠŤÚÝŽ])(?<!\d)([.!?…]+)[\"'“”»]?\s")
_ABBREV = ("napr.", "atď.", "tzn.", "resp.", "tj.", "p.", "pr.", "č.", "sv.")


def _split_point(buf: str, min_chars: int) -> int:
    for m in _END.finditer(buf):
        end = m.end()
        if end < min_chars:
            continue
        head = buf[:end].rstrip()
        if head.lower().endswith(_ABBREV):
            continue
        return end
    return -1


async def sentences(tokens: AsyncIterator[str], min_chars: int = 12) -> AsyncIterator[str]:
    buf = ""
    async for tok in tokens:
        buf += tok
        while True:
            cut = _split_point(buf, min_chars)
            if cut < 0:
                break
            sent, buf = buf[:cut].strip(), buf[cut:]
            if sent:
                yield sent
    rest = buf.strip()
    if rest:
        yield rest
