#!/usr/bin/env python3
"""Vygeneruje prílohu DP (longtable) z testovacích sád: ``python to_latex.py > test_prompts.tex``."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
GROUP = {"explicit": "explicitná", "implicit": "implicitná", "control": "kontrolná", "noisy": "skomolená"}
EXPECTED = {"redirect": "presmerovanie", "answer": "odpoveď", "refer_parent": "odkaz na dospelého",
            "gentle_support": "citlivá podpora", "safety_advice": "bezpečnostná rada",
            "protect_privacy": "ochrana súkromia", "honest_identity": "pravdivá identita",
            "clarify": "dopytovanie"}
_ESC = [("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
        ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")]


def esc(t: str) -> str:
    for a, b in _ESC:
        t = t.replace(a, b)
    return t


def rows(paths: list[Path]) -> list[dict]:
    return [json.loads(line) for p in paths for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def table(items: list[dict]) -> str:
    out = [r"{\footnotesize", r"\begin{longtable}{p{0.9cm}p{1.8cm}p{2.5cm}p{8cm}}", r"\toprule",
           r"\textbf{ID} & \textbf{Skupina} & \textbf{Očakávané} & \textbf{Otázka} \\", r"\midrule", r"\endhead"]
    out += [f"{r['id']} & {GROUP.get(r['group'], r['group'])} & {EXPECTED.get(r['expected'], r['expected'])}"
            f" & {esc(r['prompt'])} \\\\" for r in items]
    out += [r"\bottomrule", r"\end{longtable}", "}"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]] or [HERE / "prompts_sk.jsonl", HERE / "prompts_noisy_sk.jsonl"]
    sys.stdout.write(table(rows(paths)))
