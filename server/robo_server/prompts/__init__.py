"""Systémové prompty. Text vychádza z kapitoly Návrh (sekcia Dodatok: Návrh systémového promptu)."""

from __future__ import annotations

from importlib.resources import files


def load_system_prompt(name: str, age: int, interests: str, lang: str = "sk",
                       child_name: str = "") -> str:
    template = files(__package__).joinpath(f"system_{lang}.txt").read_text(encoding="utf-8")
    prompt = (
        template.replace("{MENO}", name)
        .replace("{VEK}", str(age))
        .replace("{ZAUJMY}", interests)
    )
    child_name = " ".join(child_name.split())[:30]  # iba krátke meno, bez nových riadkov
    if child_name:
        prompt += (f"\n\nMENO DIEŤAŤA (FR-09, nastavil rodič):\n- Dieťa sa volá {child_name}. "
                   "Oslov ho menom iba občas, nie v každej odpovedi.")
    return prompt
