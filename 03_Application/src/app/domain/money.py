"""Para: dahili gösterim tamsayı kuruştur. Float kabul edilmez (BR-02, ADR-23/8)."""

from __future__ import annotations

import re
from decimal import Decimal

from app.domain.errors import MoneyError

_PLAIN = re.compile(r"[0-9]+(?:[.,][0-9]{1,2})?")
_TOO_MANY_DECIMALS = re.compile(r"[0-9]+[.,][0-9]{3,}")
_DISPLAY = re.compile(r"[0-9]{1,3}(?:\.[0-9]{3})+(?:,[0-9]{2})?|[0-9]+(?:,[0-9]{2})?")


def _from_parts(whole: str, fraction: str) -> int:
    return int(whole) * 100 + int(fraction.ljust(2, "0")) if fraction else int(whole) * 100


def tl_to_kurus(value: str | int | Decimal) -> int:
    """TL girdisini kuruşa çevirir.

    Kabul: tamsayı, Decimal, "1250", "1250.50", "1250,5". Red: float, bool, negatif,
    2'den fazla ondalık, binlik+ondalık karışık biçim ("1.250,50").
    """
    if isinstance(value, (bool, float)):
        raise MoneyError("Tutar float olarak verilemez; metin veya tamsayı kullanın.")
    if isinstance(value, int):
        return _int_to_kurus(value)
    if isinstance(value, Decimal):
        return _decimal_to_kurus(value)
    if not isinstance(value, str):
        raise MoneyError("Tutar metin, tamsayı veya Decimal olmalı.")
    return _text_to_kurus(value)


def _int_to_kurus(value: int) -> int:
    if value < 0:
        raise MoneyError("Tutar negatif olamaz.")
    return value * 100


def _decimal_to_kurus(value: Decimal) -> int:
    if not value.is_finite() or value < 0:
        raise MoneyError("Tutar geçerli ve negatif olmayan bir sayı olmalı.")
    if value.as_tuple().exponent < -2:
        raise MoneyError("Tutar en fazla 2 ondalık basamak içerebilir.")
    return int(value * 100)


def _text_to_kurus(value: str) -> int:
    text = value.strip()
    if text.startswith("-"):
        raise MoneyError("Tutar negatif olamaz.")
    if "." in text and "," in text:
        raise MoneyError("Karışık sayı biçimi kabul edilmez; '1250,50' veya '1250.50' yazın.")
    if _TOO_MANY_DECIMALS.fullmatch(text):
        raise MoneyError("Tutar en fazla 2 ondalık basamak içerebilir.")
    if not _PLAIN.fullmatch(text):
        raise MoneyError("Tutar sayısal olmalı (örn. 1250,50).")
    whole, _, fraction = text.replace(",", ".").partition(".")
    return _from_parts(whole, fraction)


def parse_display_tl(text: str) -> int | None:
    """Ekranda gösterilen tutarı ("1.800,00 TL", "1800 TL") kuruşa çevirir; tutar değilse None."""
    body = text.strip().removesuffix("TL").strip()
    if _DISPLAY.fullmatch(body):
        whole, _, fraction = body.replace(".", "").partition(",")
        return _from_parts(whole, fraction)
    try:
        return tl_to_kurus(body)
    except MoneyError:
        return None


def format_tl(kurus: int) -> str:
    """12345670 → "123.456,70 TL" (Türkçe biçim: nokta binlik, virgül ondalık)."""
    if isinstance(kurus, bool) or not isinstance(kurus, int):
        raise MoneyError("Tutar kuruş cinsinden tamsayı olmalı.")
    sign = "-" if kurus < 0 else ""
    whole, fraction = divmod(abs(kurus), 100)
    return f"{sign}{whole:,}".replace(",", ".") + f",{fraction:02d} TL"


def percent_to_bp(text: str) -> int:
    """ "10" → 1000; "12,5" → 1250. Yüzde × 100 = basis point; kurallar tl_to_kurus ile aynıdır."""
    if not isinstance(text, str):
        raise MoneyError("İndirim oranı metin olarak verilmeli (örn. 10 veya 12,5).")
    return tl_to_kurus(text)
