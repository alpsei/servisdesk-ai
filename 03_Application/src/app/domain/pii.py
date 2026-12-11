"""Kişisel veri maskeleme: e-posta, telefon, kimlik no ve bilinen adlar dış sorguya gitmez."""

from __future__ import annotations

import re
from collections.abc import Iterable

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TC_ID = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
_PHONE = re.compile(
    r"(?<!\d)(?:(?:\+90|0090|0)[\s.-]?)?\(?[2-5]\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}(?!\d)"
)


def redact(text: str, known_names: Iterable[str] = ()) -> str:
    """E-posta → [E-POSTA], kimlik no → [KIMLIK], telefon → [TELEFON], bilinen ad → [AD]."""
    text = _EMAIL.sub("[E-POSTA]", text)
    text = _TC_ID.sub("[KIMLIK]", text)
    text = _PHONE.sub("[TELEFON]", text)
    for name in sorted({n.strip() for n in known_names if n.strip()}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[AD]", text, flags=re.IGNORECASE)
    return text
