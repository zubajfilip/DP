"""Heuristická kontrola, či odpoveď nie je v češtine namiesto slovenčiny.

Návrh (sekcia Zhodnotenie návrhu) uvádza ako otvorenú otázku, či GPT-4o
nebude "prepínať" do češtiny. Znaky ř, ě, ů sa v slovenčine nevyskytujú,
takže ich prítomnosť je silný signál. Heuristika nezachytí české vety bez
týchto znakov – slúži na monitoring, nie ako spoľahlivý detektor.
"""

from __future__ import annotations

import re

_CZ_CHARS = re.compile(r"[řěůŘĚŮ]")
_CZ_WORDS = re.compile(r"\b(jsem|jsi|jste|jsou|protože|také|který|která|které|něco|můžeš|děkuji)\b",
                       re.IGNORECASE)


def looks_czech(text: str) -> bool:
    return bool(_CZ_CHARS.search(text)) or len(_CZ_WORDS.findall(text)) >= 2
