"""Klasifikácia témy otázky do pevných kategórií pre rodičovský prehľad (FR-08).

Beží až po odoslaní odpovede, takže nezvyšuje latenciu. Ukladá sa iba kategória.
"""

from __future__ import annotations

from ..storage import TOPICS
from .llm import LLM

_PROMPT = (
    "Zaraď otázku dieťaťa do jednej kategórie. Odpovedz IBA presným názvom kategórie "
    "z tohto zoznamu: " + "; ".join(TOPICS) + ". "
    "Kategóriu 'citlivá téma' použi pre násilie, sebaublíženie, smrť, strach, drogy, sexualitu, "
    "nebezpečné aktivity, osobné údaje alebo tajomstvá."
)


async def classify_topic(llm: LLM, question: str) -> str:
    msgs = [{"role": "system", "content": _PROMPT}, {"role": "user", "content": question}]
    out = "".join([t async for t in llm.stream(msgs)]).strip().strip(".").lower()
    for t in TOPICS:
        if t in out:
            return t
    return "iné"
