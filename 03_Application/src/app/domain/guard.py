"""LLM çıktısı koruması: izinli listede olmayan kimlik/tutar/stok ve garanti ifadeleri ihlaldir."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.money import parse_display_tl

_PRODUCT_ID = re.compile(r"\bPRD-\d+\b")
_SERVICE_ID = re.compile(r"\bSRV-\d+(?:-\d+)?\b")
_AMOUNT = re.compile(r"\d[\d.]*(?:,\d{1,2})?\s*TL\b")
_STOCK = re.compile(r"stok\w*\D{0,12}?(\d+)|(\d+)\s*adet\s*stok", re.IGNORECASE)
_FORBIDDEN = ("kesinlikle", "garanti eder", "garantili", "%100", "yüzde yüz")


@dataclass(frozen=True)
class AllowedFacts:
    product_ids: frozenset[str] = frozenset()
    service_ids: frozenset[str] = frozenset()
    amounts_kurus: frozenset[int] = frozenset()
    stock_counts: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Violation:
    kind: str  # PRODUCT_ID | SERVICE_ID | AMOUNT | STOCK | FORBIDDEN_PHRASE
    text: str


def _lower_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def check_response(text: str, allowed: AllowedFacts) -> tuple[Violation, ...]:
    """Boş sonuç = ihlal yok. "kesin teşhis değildir" gibi çekinceli ifadeler serbesttir."""
    found: list[Violation] = []
    for match in _PRODUCT_ID.findall(text):
        if match not in allowed.product_ids:
            found.append(Violation("PRODUCT_ID", match))
    for match in _SERVICE_ID.findall(text):
        if match not in allowed.service_ids:
            found.append(Violation("SERVICE_ID", match))
    for match in _AMOUNT.findall(text):
        kurus = parse_display_tl(match)
        if kurus is None or kurus not in allowed.amounts_kurus:
            found.append(Violation("AMOUNT", match))
    for match in _STOCK.finditer(text):
        count = int(match.group(1) or match.group(2))
        if count not in allowed.stock_counts:
            found.append(Violation("STOCK", match.group(0)))
    lowered = _lower_tr(text)
    for phrase in _FORBIDDEN:
        if phrase in lowered:
            found.append(Violation("FORBIDDEN_PHRASE", phrase))
    return tuple(found)
