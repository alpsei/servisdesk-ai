"""Kişisel veri maskeleme: e-posta, telefon, kimlik no ve bilinen adlar dış sorguya gitmez."""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.domain.text import ascii_digits

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TC_ID = re.compile(r"(?<![0-9])[1-9][0-9]{10}(?![0-9])")
_PHONE = re.compile(
    r"(?<![0-9])(?:(?:\+90|0090|0)[\s.-]?)?"  # ülke/alan öneki
    r"\(?[2-5][0-9]{2}\)?[\s.-]?[0-9]{3}[\s.-]?[0-9]{2}[\s.-]?[0-9]{2}(?![0-9])"
)


def redact(text: str, known_names: Iterable[str] = ()) -> str:
    """E-posta → [E-POSTA], kimlik no → [KIMLIK], telefon → [TELEFON], bilinen ad → [AD]."""
    text = ascii_digits(text)  # ٠٥٣٢... gibi rakamlarla yazılmış numaralar da maskelenir
    text = _EMAIL.sub("[E-POSTA]", text)
    text = _TC_ID.sub("[KIMLIK]", text)
    text = _PHONE.sub("[TELEFON]", text)
    for name in sorted({n.strip() for n in known_names if n.strip()}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[AD]", text, flags=re.IGNORECASE)
    return text
