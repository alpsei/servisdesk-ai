"""Türkçe metin yardımcıları."""

from __future__ import annotations

import unicodedata


def lower_tr(text: str) -> str:
    """Türkçe küçük harf: İ→i, I→ı (Python'un varsayılanı I→i yapar ve İ'yi bozar)."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def ascii_digits(text: str) -> str:
    """Unicode ondalık rakamları (Arapça-Hint, tam genişlik, Devanagari...) ASCII'ye çevirir."""
    return "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() and not ch.isascii() else ch for ch in text
    )


def has_non_ascii_digit(text: str) -> bool:
    return any(ch.isdecimal() and not ch.isascii() for ch in text)


def fold_tr(text: str) -> str:
    """Arama/anahtar kelime için: küçük harf ve ı/i, ş/s, ç/c, ğ/g, ö/o, ü/u farkını eler."""
    table = str.maketrans("ışçğöü", "iscgou")
    return lower_tr(text).translate(table)
