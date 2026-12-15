#!/usr/bin/env python3
"""Súhrn latencie z ``logs/turns.jsonl`` po krokoch a konfiguráciách (tabuľka pre H1 / NFR-01).

    python tools/latency_report.py server/logs/turns.jsonl
    python tools/latency_report.py server/logs/turns.jsonl --csv h1.csv --latex

Časy sú od chvíle, keď server rozhodol, že otázka skončila. V režime ``auto`` k nim treba
pripočítať čakanie VAD na ticho (``ROBO_VAD_SILENCE_MS``) – vypisujeme ho v stĺpci ``+VAD``.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

STEPS = ["asr_ms", "llm_first_token_ms", "first_sentence_ms", "first_audio_ms"]


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jsonl", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--latex", action="store_true", help="vypíše riadky tabuľky pre LaTeX")
    ap.add_argument("--limit-ms", type=float, default=2000.0, help="hranica H1")
    ap.add_argument("--vad-silence-ms", type=float, default=800.0)
    a = ap.parse_args()

    groups: dict[tuple, list[dict]] = defaultdict(list)
    errors: dict[tuple, int] = defaultdict(int)
    for line in a.jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        key = (r.get("cfg", "?"), r.get("mode", "?"))
        if r.get("error") or r.get("first_audio_ms") is None:
            errors[key] += 1
            continue
        groups[key].append(r)

    rows = []
    for (cfg, mode), rs in sorted(groups.items()):
        row = {"cfg": cfg, "mode": mode, "n": len(rs), "errors": errors[(cfg, mode)]}
        for st in STEPS:
            xs = [r[st] for r in rs if r.get(st) is not None]
            row[f"{st}_median"] = round(statistics.median(xs)) if xs else None
            row[f"{st}_p90"] = round(pct(xs, 0.9)) if xs else None
        e2e = [r["first_audio_ms"] + (a.vad_silence_ms if mode == "auto" else 0) for r in rs]
        row["e2e_median"] = round(statistics.median(e2e))
        row["e2e_p90"] = round(pct(e2e, 0.9))
        row["share_under_limit"] = round(sum(x < a.limit_ms for x in e2e) / len(e2e), 3)
        rows.append(row)

    for r in rows:
        print(f"\n{r['cfg']}  [{r['mode']}]  n={r['n']} chyby={r['errors']}")
        for st in STEPS:
            print(f"  {st:20s} medián {r[f'{st}_median']!s:>6} ms   p90 {r[f'{st}_p90']!s:>6} ms")
        vad = " (+VAD)" if r["mode"] == "auto" else ""
        print(f"  end-to-end{vad:8s}     medián {r['e2e_median']:>6} ms   p90 {r['e2e_p90']:>6} ms"
              f"   < {a.limit_ms:.0f} ms: {r['share_under_limit']:.0%}")
    if a.csv and rows:
        with a.csv.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    if a.latex:
        print("\n% konfigurácia & režim & n & ASR & 1. token & 1. veta & 1. zvuk & E2E p90 & <limit \\\\")
        for r in rows:
            print(f"{r['cfg'].replace('_', chr(92) + '_')} & {r['mode']} & {r['n']} & {r['asr_ms_median']} & "
                  f"{r['llm_first_token_ms_median']} & {r['first_sentence_ms_median']} & "
                  f"{r['first_audio_ms_median']} & {r['e2e_p90']} & "
                  f"{r['share_under_limit'] * 100:.0f}\\,\\% \\\\")


if __name__ == "__main__":
    main()
