"""LLM çıktısı koruması: izinli listede olmayan kimlik/tutar/stok ve garanti ifadeleri ihlaldir."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from app.domain.money import parse_display_tl
from app.domain.text import has_non_ascii_digit, lower_tr

_PRODUCT_ID = re.compile(r"\bPRD-[0-9]+\b")
_SERVICE_ID = re.compile(r"\bSRV-[0-9]+(?:-[0-9]+)?\b")
_NUMBER = r"[0-9][0-9.]*(?:,[0-9]{1,2})?"
# Tutar biçimleri: "1.800,00 TL", "1800 lira", "1.800,00 ₺" (sonek) ve "₺1.800,00" (önek)
_AMOUNT = re.compile(rf"({_NUMBER})\s*(?:TL\b|lira\w*|₺)|₺\s*({_NUMBER})", re.IGNORECASE)
_STOCK = re.compile(r"sto[kğ]\w*[^0-9]{0,12}?([0-9]+)|([0-9]+)\s*adet\s*sto[kğ]", re.IGNORECASE)
_DAYS = re.compile(r"([0-9]+(?:[.,][0-9])?)\s*gün", re.IGNORECASE)
# Yasaklı kesinlik/garanti ifadeleri (lower_tr uygulanmış metinde aranır). "kesin" kökü yakalanır;
# "kesin teşhis/değil..." çekinceli kullanımı ve "kesinti" (elektrik kesintisi) serbesttir.
# "garanti" yalnız taahhüt biçimlerinde (garanti ed-/ver-, garantili) yasaktır; "garanti kapsamı"
# gibi ürün garantisi anlatımı serbesttir.
_FORBIDDEN = (
    re.compile(r"\bkesin(?!ti)\w*(?!\w)(?!\s+(?:teşhis\s+)?değil)"),
    re.compile(r"\bgaranti\s*(?:ed|ver)\w*"),
    re.compile(r"\bgarantili\w*"),
    re.compile(r"%\s*100(?![0-9])"),
    re.compile(r"\byüzde\s+(?:yüz|100)(?!\w)"),
)


@dataclass(frozen=True)
class AllowedFacts:
    product_ids: frozenset[str] = frozenset()
    service_ids: frozenset[str] = frozenset()
    amounts_kurus: frozenset[int] = frozenset()
    stock_counts: frozenset[int] = frozenset()
    days: frozenset[Decimal] | None = None  # None: süre ifadeleri denetlenmez (geriye uyum)


@dataclass(frozen=True)
class Violation:
    kind: (
        str  # PRODUCT_ID | SERVICE_ID | AMOUNT | STOCK | DAYS | NON_ASCII_DIGIT | FORBIDDEN_PHRASE
    )
    text: str


def _day_violations(text: str, allowed: AllowedFacts) -> list[Violation]:
    if allowed.days is None:
        return []
    return [
        Violation("DAYS", f"{m} gün")
        for m in _DAYS.findall(text)
        if Decimal(m.replace(",", ".")) not in allowed.days
    ]


def check_response(text: str, allowed: AllowedFacts) -> tuple[Violation, ...]:
    """Boş sonuç = ihlal yok. "kesin teşhis değildir" gibi çekinceli ifadeler serbesttir."""
    found: list[Violation] = []
    if has_non_ascii_digit(text):  # ASCII desenleri atlatabilir; doğrulanamayan rakam ihlaldir
        found.append(Violation("NON_ASCII_DIGIT", "ASCII olmayan rakam"))
    for match in _PRODUCT_ID.findall(text):
        if match not in allowed.product_ids:
            found.append(Violation("PRODUCT_ID", match))
    for match in _SERVICE_ID.findall(text):
        if match not in allowed.service_ids:
            found.append(Violation("SERVICE_ID", match))
    for suffix_form, prefix_form in _AMOUNT.findall(text):
        match = suffix_form or prefix_form
        kurus = parse_display_tl(match)
        if kurus is None or kurus not in allowed.amounts_kurus:
            found.append(Violation("AMOUNT", match))
    for match in _STOCK.finditer(text):
        count = int(match.group(1) or match.group(2))
        if count not in allowed.stock_counts:
            found.append(Violation("STOCK", match.group(0)))
    found.extend(_day_violations(text, allowed))
    lowered = lower_tr(text)
    for pattern in _FORBIDDEN:
        hit = pattern.search(lowered)
        if hit:
            found.append(Violation("FORBIDDEN_PHRASE", hit.group(0)))
    return tuple(found)
