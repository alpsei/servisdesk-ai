"""Türkçe metin yardımcıları."""

from __future__ import annotations


def lower_tr(text: str) -> str:
    """Türkçe küçük harf: İ→i, I→ı (Python'un varsayılanı I→i yapar ve İ'yi bozar)."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def fold_tr(text: str) -> str:
    """Arama/anahtar kelime için: küçük harf ve ı/i, ş/s, ç/c, ğ/g, ö/o, ü/u farkını eler."""
    table = str.maketrans("ışçğöü", "iscgou")
    return lower_tr(text).translate(table)
