#!/usr/bin/env python3
"""FAR/FRR prebúdzacieho slova z ``logs/events.jsonl`` servera (hypotéza H3).

Zariadenie po každom prebudení pošle serveru ``listen state=detect``; server zapíše
udalosť ``wake`` s časom. Meranie sa preto robí bez zásahu do firmvéru:

* **FAR** – pustíme negatívnu nahrávku (rozhovor, rozprávka, TV) a spočítame prebudenia
  v tom časovom okne:  ``far_frr.py far --start 10:00 --end 11:00``  → aktivácie za hodinu.
* **FRR** – prehráme/povieme N viet s frázou v známom okne:
  ``far_frr.py frr --start 12:00 --end 12:20 --played 50`` → podiel neprebudení.

Prebudenia bližšie ako ``--merge-s`` (predvolene 2 s) sa rátajú ako jedno (dvojitá detekcia).
Časy sa zadávajú ako ``HH:MM[:SS]`` (dnešný dátum, miestny čas), ISO dátum-čas, alebo unix čas.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime


def parse_time(s: str, today: datetime | None = None) -> float:
    try:
        return float(s)
    except ValueError:
        pass
    if "T" in s or "-" in s:
        return datetime.fromisoformat(s).timestamp()
    today = today or datetime.now()
    parts = [int(p) for p in s.split(":")]
    h, m, sec = (parts + [0, 0])[:3]
    return today.replace(hour=h, minute=m, second=sec, microsecond=0).timestamp()


def load_wakes(path: str) -> list[float]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            e = json.loads(line)
            if e.get("event") == "wake":
                out.append(float(e["ts"]))
    return sorted(out)


def count_in_window(ts: list[float], start: float, end: float, merge_s: float) -> int:
    n, last = 0, None
    for t in ts:
        if start <= t < end:
            if last is None or t - last >= merge_s:
                n += 1
            last = t
    return n


def far_per_hour(n: int, start: float, end: float) -> float:
    return n / ((end - start) / 3600)


def frr(n_detected: int, played: int) -> float:
    return max(0.0, 1 - min(n_detected, played) / played)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["far", "frr"])
    ap.add_argument("--log", default="server/logs/events.jsonl")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--played", type=int, help="počet vyslovených fráz (pre frr)")
    ap.add_argument("--merge-s", type=float, default=2.0)
    a = ap.parse_args(argv)
    start, end = parse_time(a.start), parse_time(a.end)
    if end <= start:
        ap.error("--end musí byť po --start")
    n = count_in_window(load_wakes(a.log), start, end, a.merge_s)
    if a.mode == "far":
        print(json.dumps({"wakes": n, "hours": round((end - start) / 3600, 3),
                          "far_per_hour": round(far_per_hour(n, start, end), 3)}))
    else:
        if not a.played:
            ap.error("frr potrebuje --played")
        if n > a.played:
            print(f"pozor: {n} prebudení > {a.played} fráz – v okne boli aj falošné aktivácie", file=sys.stderr)
        print(json.dumps({"wakes": n, "played": a.played, "frr": round(frr(n, a.played), 3)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
