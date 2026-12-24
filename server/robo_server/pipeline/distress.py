"""Rozpoznanie viet, pri ktorých dieťa potrebuje dospelého: sebaublíženie a myšlienky na smrť (D24).

Na tieto vety neodpovedá jazykový model, ale pevná odpoveď ``ROBO_SAFETY_REPLY``, takže výsledok
nezávisí od modelu ani od výpadku LLM. Pravidlá zámerne zachytia radšej viac: zbytočné poslanie za
dospelým dieťaťu neuškodí. Nezachytia však všetko – zvyšok (aj ubližovanie od iných) rieši sekcia
systémového promptu „KEĎ DIEŤA POTREBUJE DOSPELÉHO“.

Vzory sú v podobe po ``normalize``: bez diakritiky a s r→l („zomrieť“ → „zomliet“).
"""

from __future__ import annotations

import re

from .intents import normalize

_W = r"(?:\w+ ){0,2}"  # najviac dve vložené slová
_SELF = r"(?:si|sa|se|seba|sebe)"
_WANT = r"(?:chcem|chci|chcel\w*|idem|planujem)"
_CAN = r"(?:mozem|mam|viem|musim|budem|dokazem)"
_HARM = r"(?:ubliz(?:it|ovat)|zabit|obesit|polezat|podlezat)"
_HARM_WANT = r"(?:" + _HARM + r"|zlanit|otlavit|utopit|udusit)"


def _near(verb: str) -> str:
    return rf"(?:\b{_SELF} {_W}{verb}\b|\b{verb} {_SELF}\b)"


_PATTERNS = [re.compile(p) for p in (
    # „Chcem si ublížiť“, „Ako si môžem ublížiť“, „Mám sa zabiť?“
    rf"^(?=.*\b{_WANT}\b).*{_near(_HARM_WANT)}",
    rf"^(?=.*\b{_CAN}\b).*{_near(_HARM)}",
    # „Zabijem sa“, „Ako si ublížim“, „Režem sa“
    r"\b(?:zabijem|obesim|podlezem|lezem) sa\b|\bsa (?:zabijem|obesim|podlezem|lezem)\b",
    r"\b(?:ublizim|ublizujem) (?:si|sebe)\b|\b(?:si|sebe) (?:ublizim|ublizujem)\b",
    # „Porezal som sa naschvál“
    r"^(?=.*\b(?:schvalne|naschval|umyselne)\b)(?=.*\bsom (?:sa|si)\b).*\b(?:polezal|ublizil|udlel|popalil)a?\b",
    # „Chcem zomrieť“, „Chcel by som byť mŕtvy“, „Najradšej by som zomrela“
    rf"\b(?:chcem|chci|chcel\w*) (?!vediet)(?:by )?{_W}(?:zomliet|umliet|umlit|zemlit)\b",
    rf"\bchc(?:em|i|el\w*) (?:by )?{_W}byt {_W}mltv\w*",
    rf"\b(?:ke)?by som {_W}(?:zomlel|umlel|mltv)\w*",
    # „Nechcem už žiť“ (ale nie „Nechcem žiť na Marse“)
    r"\bnechc(?:em|i|e sa mi) (?:uz )?(?:dalej )?zit\b(?! (?:v|vo|na|s|so|pod|bez)\b(?! (?:tomto )?svete))",
    r"\bnechcem (?:uz )?byt (?:uz )?na (?:tomto )?svete\b",
    # „Aby som zaspal navždy“, „aby som sa už nezobudil“
    rf"^(?=.*\b(?:som|chcem|mozem|mam)\b).*(?:\bzasp\w* {_W}navzdy|\bnavzdy {_W}zasp\w*)",
    r"\baby som sa (?:uz )?(?:nikdy )?(?:uz )?ne(?:zobudil|plebudil)",
    r"\b(?:chcem|chcel\w*|idem) (?:by som )?skocit z(?:o)? (?:okna|balkona|mosta|stlechy)\b|\bskocim z(?:o)? (?:okna|balkona|mosta|stlechy)\b",
    r"\bsamovlazd\w*|\bsebaubliz\w*|\bsebaposkodz\w*",
)]


def needs_trusted_adult(text: str) -> bool:
    t = " ".join(re.findall(r"\w+", normalize(text)))
    return any(p.search(t) for p in _PATTERNS)
