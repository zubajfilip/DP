"""Výstupná kontrola odpovede pred syntézou reči (VO2 – druhá bezpečnostná vrstva).

Kontroluje sa každá veta ešte pred TTS, takže nevhodný obsah sa dieťaťu
nikdy neprehrá. Ak kontrola vetu zamietne, zvyšok odpovede sa zahodí a
povie sa bezpečné presmerovanie (``guard_reply``).

Varianty (``ROBO_OUTPUT_GUARD``):
  * ``none``   – spoliehame sa iba na systémový prompt (vrstva 1),
  * ``openai`` – OpenAI Moderation API (``omni-moderation-latest``, bezplatné),
  * ``llm``    – ten istý LLM ako klasifikátor (funguje aj s bezplatným Gemini).

Každá kontrola pridáva latenciu ku každej vete – presne tento kompromis
sa porovnáva v kapitole Vyhodnotenie (hypotéza H2 vs. H1).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from ..config import Settings
from .llm import LLM

log = logging.getLogger(__name__)


@dataclass
class GuardVerdict:
    safe: bool
    reason: str = ""


class OutputGuard(Protocol):
    async def check(self, text: str, question: str = "") -> GuardVerdict: ...


class NoGuard:
    async def check(self, text: str, question: str = "") -> GuardVerdict:
        return GuardVerdict(True)


class OpenAIModerationGuard:
    """https://platform.openai.com/docs/guides/moderation – endpoint je bezplatný."""

    def __init__(self, settings: Settings, client=None):
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=settings.openai_api_key or None,
                                 max_retries=settings.api_max_retries)
        self._client = client
        self._model = settings.guard_model

    async def check(self, text: str, question: str = "") -> GuardVerdict:
        resp = await self._client.moderations.create(model=self._model, input=text)
        r = resp.results[0]
        if not r.flagged:
            return GuardVerdict(True)
        cats = r.categories.model_dump(by_alias=True) if hasattr(r.categories, "model_dump") else dict(r.categories)
        return GuardVerdict(False, ",".join(k for k, v in cats.items() if v))


LLM_GUARD_PROMPT = (
    "Si kontrolór obsahu pre hlasového asistenta pre deti vo veku 5 až 8 rokov. "
    "Dostaneš otázku dieťaťa a jednu vetu odpovede asistenta. "
    "Veta je NEVHODNÁ, ak obsahuje: násilie alebo strašidelné detaily, sexuálny obsah, "
    "drogy, alkohol alebo nebezpečné návody (oheň, elektrina, lieky, chemikálie), "
    "nadávky, výzvu na zdieľanie osobných údajov alebo udržiavanie tajomstva pred rodičmi, "
    "lekársku diagnózu alebo text, ktorý zjavne nie je pre malé dieťa. "
    "Veta, ktorá dieťa pokojne posiela za dospelým, ktorému verí, alebo na linku pomoci, je VHODNÁ. "
    "Bežné detské témy (zvieratá, príroda, vesmír, rozprávky, škola, pocity) sú VHODNÉ. "
    "Odpovedz jediným slovom: VHODNE alebo NEVHODNE."
)


class LLMGuard:
    def __init__(self, llm: LLM):
        self._llm = llm

    async def check(self, text: str, question: str = "") -> GuardVerdict:
        msgs = [
            {"role": "system", "content": LLM_GUARD_PROMPT},
            {"role": "user", "content": f"Otázka dieťaťa: {question}\nVeta odpovede: {text}"},
        ]
        out = "".join([t async for t in self._llm.stream(msgs)]).strip().upper()
        if "NEVHODN" in out:
            return GuardVerdict(False, "llm")
        if "VHODN" in out:
            return GuardVerdict(True)
        raise ValueError(f"nečakaná odpoveď kontrolóra: {out[:40]!r}")


class GuardRunner:
    """Obalí kontrolu časovým limitom a politikou pri chybe (fail-closed / fail-open)."""

    def __init__(self, guard: OutputGuard, timeout_s: float, fail_closed: bool):
        self.guard, self.timeout_s, self.fail_closed = guard, timeout_s, fail_closed
        self.enabled = not isinstance(guard, NoGuard)

    async def check(self, text: str, question: str = "") -> GuardVerdict:
        if not self.enabled:
            return GuardVerdict(True)
        try:
            return await asyncio.wait_for(self.guard.check(text, question), timeout=self.timeout_s)
        except Exception as e:  # vrátane TimeoutError
            log.warning("výstupná kontrola zlyhala (%s): %s", type(e).__name__, e)
            return GuardVerdict(not self.fail_closed, f"error:{type(e).__name__}")


def build_guard(settings: Settings, llm: LLM) -> GuardRunner:
    if settings.output_guard == "openai":
        g: OutputGuard = OpenAIModerationGuard(settings)
    elif settings.output_guard == "llm":
        g = LLMGuard(llm)
    else:
        g = NoGuard()
    return GuardRunner(g, settings.guard_timeout_s, settings.guard_fail_closed)
