"""Türkçe metin yardımcıları."""

from __future__ import annotations


def lower_tr(text: str) -> str:
    """Türkçe küçük harf: İ→i, I→ı (Python'un varsayılanı I→i yapar ve İ'yi bozar)."""
    return text.replace("İ", "i").replace("I", "ı").lower()
