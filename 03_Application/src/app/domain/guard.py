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
_STOCK_WORD = re.compile(r"sto[kğ]\w*", re.IGNORECASE)
_STOCK_AFTER = re.compile(r"[^0-9]{0,12}?([0-9]+)")
_STOCK_BEFORE = re.compile(r"([0-9]+)\s*adet\s*sto[kğ]", re.IGNORECASE)
# "stok" sözcüğünden sonraki pencerede stok sayısı OLMAYAN sayılar: ürün/servis kimlikleri ve
# birimli değerler ("stokta PRD-14 ve 32 GB ..." -> 14 ve 32 stok iddiası değildir).
_NOT_A_COUNT = re.compile(
    r"\b(?:PRD|SRV)-[0-9]+(?:-[0-9]+)?|"
    r"[0-9][0-9.,]*\s*(?:gb|tb|mb|tl|lira\w*|₺|gün|mt/s|mt|mhz|ghz|w|mm|%)(?![a-zçğıöşü])",
    re.IGNORECASE,
)
_STOCK_WINDOW = 40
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


def _stock_violations(text: str, allowed: AllowedFacts) -> list[Violation]:
    claims: list[tuple[int, str]] = [
        (int(m.group(1)), m.group(0)) for m in _STOCK_BEFORE.finditer(text)
    ]
    for word in _STOCK_WORD.finditer(text):
        window = _NOT_A_COUNT.sub(" ", text[word.end() : word.end() + _STOCK_WINDOW])
        after = _STOCK_AFTER.match(window)
        if after:
            claims.append((int(after.group(1)), word.group(0) + after.group(0)))
    return [Violation("STOCK", raw) for count, raw in claims if count not in allowed.stock_counts]


def check_response(text: str, allowed: AllowedFacts) -> tuple[Violation, ...]:
    """Boş sonuç = ihlal yok. "kesin teşhis değildir" gibi çekinceli ifadeler serbesttir."""
    found: list[Violation] = []
    if has_non_ascii_digit(text):  # ASCII desenleri atlatabilir; doğrulanamayan rakam ihlaldir
        found.append(Violation("NON_ASCII_DIGIT", "ASCII olmayan rakam"))
    found.extend(_id_violations(text, allowed))
    found.extend(_amount_violations(text, allowed))
    found.extend(_stock_violations(text, allowed))
    found.extend(_day_violations(text, allowed))
    found.extend(_forbidden_violations(text))
    return tuple(found)


def _id_violations(text: str, allowed: AllowedFacts) -> list[Violation]:
    found = [
        Violation("PRODUCT_ID", m)
        for m in _PRODUCT_ID.findall(text)
        if m not in allowed.product_ids
    ]
    found += [
        Violation("SERVICE_ID", m)
        for m in _SERVICE_ID.findall(text)
        if m not in allowed.service_ids
    ]
    return found


def _amount_violations(text: str, allowed: AllowedFacts) -> list[Violation]:
    found = []
    for suffix_form, prefix_form in _AMOUNT.findall(text):
        match = suffix_form or prefix_form
        kurus = parse_display_tl(match)
        if kurus is None or kurus not in allowed.amounts_kurus:
            found.append(Violation("AMOUNT", match))
    return found


def _forbidden_violations(text: str) -> list[Violation]:
    lowered = lower_tr(text)
    hits = (pattern.search(lowered) for pattern in _FORBIDDEN)
    return [Violation("FORBIDDEN_PHRASE", hit.group(0)) for hit in hits if hit]
