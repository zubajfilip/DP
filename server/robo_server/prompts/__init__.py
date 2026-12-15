"""Systémové prompty. Text vychádza z kapitoly Návrh (sekcia Dodatok: Návrh systémového promptu)."""

from __future__ import annotations

from importlib.resources import files


def load_system_prompt(name: str, age: int, interests: str, lang: str = "sk") -> str:
    template = files(__package__).joinpath(f"system_{lang}.txt").read_text(encoding="utf-8")
    return (
        template.replace("{MENO}", name)
        .replace("{VEK}", str(age))
        .replace("{ZAUJMY}", interests)
    )
