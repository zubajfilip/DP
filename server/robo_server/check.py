"""Kontrola pred prvým zapojením dosky: overí kľúče a poskytovateľov bez zariadenia.

Spustenie (v priečinku ``server`` s vyplneným ``.env``)::

    robo-check                 # LLM -> TTS -> ASR (prepis vlastnej syntézy)
    robo-check --question "Prečo prší?"

Postup: systémový prompt + otázka idú do LLM, odpoveď sa očistí ako v relácii
(``speakable``), syntetizuje sa a výsledné audio sa pošle späť do ASR. Ak prepis
zhruba zodpovedá odpovedi, fungujú všetky tri služby aj kľúče. Vypíšu sa časy
jednotlivých krokov; nejde o meranie latencie systému (to robí ``turns.jsonl``).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass, field

from .config import Settings, config_label, get_settings
from .pipeline.asr import build_asr
from .pipeline.llm import build_llm
from .pipeline.speech_text import speakable
from .pipeline.tts import build_tts
from .prompts import load_system_prompt


@dataclass
class StepResult:
    name: str
    ok: bool
    ms: float = 0.0
    detail: str = ""


@dataclass
class CheckReport:
    steps: list[StepResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(s.ok for s in self.steps)

    def lines(self) -> list[str]:
        out = []
        for s in self.steps:
            mark = "OK " if s.ok else "CHYBA"
            out.append(f"[{mark}] {s.name:<4} {s.ms:7.0f} ms  {s.detail}")
        return out


def _error(e: BaseException) -> str:
    msg = str(e).strip().splitlines()[0] if str(e).strip() else ""
    return f"{type(e).__name__}: {msg}"[:300]


async def run_check(settings: Settings, question: str, asr=None, llm=None, tts=None) -> CheckReport:
    report = CheckReport()

    # 1) LLM
    reply = ""
    t0 = time.perf_counter()
    try:
        llm = llm or build_llm(settings)
        system = load_system_prompt(settings.assistant_name, settings.child_age, settings.child_interests)
        parts = []
        async for tok in llm.stream([{"role": "system", "content": system},
                                     {"role": "user", "content": question}]):
            parts.append(tok)
        reply = speakable("".join(parts))
        ok = bool(reply.strip())
        report.steps.append(StepResult("LLM", ok, (time.perf_counter() - t0) * 1000,
                                       reply if ok else "prázdna odpoveď – pri modeloch, ktoré premýšľajú (gpt-oss), zvýš ROBO_LLM_MAX_TOKENS"))
    except Exception as e:  # noqa: BLE001 – chceme vypísať akúkoľvek chybu poskytovateľa
        report.steps.append(StepResult("LLM", False, (time.perf_counter() - t0) * 1000, _error(e)))

    # 2) TTS (aj keď LLM zlyhal, nech je vidieť stav všetkých kľúčov)
    text = reply or "Ahoj, ja som tvoj hlasový kamarát."
    pcm = b""
    t0 = time.perf_counter()
    try:
        tts = tts or build_tts(settings)
        chunks = [c async for c in tts.synthesize(text)]
        pcm = b"".join(chunks)
        rate = getattr(tts, "sample_rate", settings.tts_sample_rate)
        dur = len(pcm) / 2 / rate if rate else 0.0
        report.steps.append(StepResult("TTS", len(pcm) > 0, (time.perf_counter() - t0) * 1000,
                                       f"{dur:.1f} s zvuku, {rate} Hz"))
    except Exception as e:  # noqa: BLE001
        report.steps.append(StepResult("TTS", False, (time.perf_counter() - t0) * 1000, _error(e)))
        rate = 0

    # 3) ASR na vlastnej syntéze
    t0 = time.perf_counter()
    if not pcm:
        report.steps.append(StepResult("ASR", False, 0.0, "preskočené – chýba audio z TTS"))
        return report
    try:
        asr = asr or build_asr(settings)
        heard = await asr.transcribe(pcm, rate)
        report.steps.append(StepResult("ASR", bool(heard.strip()), (time.perf_counter() - t0) * 1000,
                                       heard or "prázdny prepis"))
    except Exception as e:  # noqa: BLE001
        report.steps.append(StepResult("ASR", False, (time.perf_counter() - t0) * 1000, _error(e)))
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--question", default="Prečo je obloha modrá?")
    args = ap.parse_args(argv)
    s = get_settings()
    print("Konfigurácia:", config_label(s))
    report = asyncio.run(run_check(s, args.question))
    print("\n".join(report.lines()))
    if report.ok:
        print("Všetko funguje – môžeš spustiť robo-server a zapojiť dosku.")
    else:
        print("Niečo zlyhalo – skontroluj kľúče a názvy modelov v .env (docs/first-run.md).")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
