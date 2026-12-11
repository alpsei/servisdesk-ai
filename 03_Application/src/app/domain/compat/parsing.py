"""Teknik veri ayrıştırıcıları. Ayrıştırılamayan değer None döner (= bilinmiyor; tahmin yok)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

_BIOS = re.compile(r"[vV]?([0-9]+(?:\.[0-9]+)*)")
_CONNECTOR = re.compile(r"(?P<name>.+?)\s*x\s*(?P<count>[0-9]+)", re.IGNORECASE)
_PIN_NAME = re.compile(r"[0-9]+-pin")
_PCIE_GEN = re.compile(r"(?:pcie\s*)?([0-9])(?:\.[0-9])?", re.IGNORECASE)
_SIXTEEN_PIN_ALIASES = {"12v-2x6", "12vhpwr", "16-pin"}


def is_unknown(value: Any) -> bool:
    """None, boş metin ve "null" bilinmiyor demektir. "yok" bilinen bir değerdir."""
    return value is None or (isinstance(value, str) and value.strip().lower() in ("", "null"))


def to_number(value: Any) -> int | float | None:
    """Sayısal alan: int/float veya sayı metni; aksi halde None. bool sayı sayılmaz."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            try:
                return float(value.strip().replace(",", "."))
            except ValueError:
                return None
    return None


def to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "evet", "yes", "1"):
            return True
        if text in ("false", "hayır", "hayir", "no", "0"):
            return False
    return None


def as_list(value: Any) -> list[str] | None:
    """';' ayraçlı metin veya liste → temiz metin listesi; bilinmiyorsa None."""
    if is_unknown(value):
        return None
    if isinstance(value, str):
        items = value.split(";")
    elif isinstance(value, (list, tuple, set, frozenset)):
        items = list(value)
    else:
        items = [value]  # tek sayı/değer ("3200") liste gibi okunur; çökme yok
    return [str(item).strip() for item in items if str(item).strip()]


def parse_bios(value: Any) -> tuple[int, ...] | None:
    """ "1205" → (1205,); "1.10.3" → (1, 10, 3); "F.20" gibi ayrıştırılamayan → None."""
    if isinstance(value, bool) or is_unknown(value):
        return None
    match = _BIOS.fullmatch(str(value).strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def compare_bios(left: Sequence[int], right: Sequence[int]) -> int:
    """Sayısal karşılaştırma (metin değil): 1.10 > 1.9; eksik bölümler 0 sayılır. -1/0/1 döner."""
    size = max(len(left), len(right))
    a = tuple(left) + (0,) * (size - len(left))
    b = tuple(right) + (0,) * (size - len(right))
    return (a > b) - (a < b)


def _normalize_connector(name: str) -> str | None:
    key = name.strip().lower().replace(" ", "")
    if key in _SIXTEEN_PIN_ALIASES:
        return "16-pin"
    return key if _PIN_NAME.fullmatch(key) else None


def _connector_pairs(value: Any) -> list[tuple[Any, Any]] | None:
    """(ad, adet) çiftleri; "yok" → boş liste; ayrıştırılamayan/bilinmeyen → None."""
    if is_unknown(value):
        return None
    if isinstance(value, dict):
        return list(value.items())
    if not isinstance(value, str):
        return None
    if value.strip().lower() == "yok":
        return []
    pairs = []
    for token in value.split(";"):
        match = _CONNECTOR.fullmatch(re.sub(r"\([^)]*\)", "", token).strip())
        if not match:
            return None
        pairs.append((match.group("name"), match.group("count")))
    return pairs


def parse_connectors(value: Any) -> dict[str, int] | None:
    """ "8-pin (6+2) x3;12V-2x6 x1" → {"8-pin": 3, "16-pin": 1}. "yok" → {}.

    12V-2x6 / 12VHPWR / 16-pin tek tür sayılır; "(6+2)" atılır; adaptörler dikkate alınmaz.
    """
    pairs = _connector_pairs(value)
    if pairs is None:
        return None
    result: dict[str, int] = {}
    for name, count in pairs:
        normalized = _normalize_connector(str(name))
        number = to_number(count)
        if normalized is None or not isinstance(number, int) or number < 0:
            return None
        result[normalized] = result.get(normalized, 0) + number
    return result


def parse_pcie_gen(value: Any) -> int | None:
    """ "PCIe 4.0 x16" / "4.0" / 4 → 4. "yok" ve ayrıştırılamayanlar None."""
    if isinstance(value, bool) or is_unknown(value):
        return None
    if isinstance(value, (int, float)):
        return int(value) if 1 <= value < 8 else None
    match = _PCIE_GEN.match(str(value).strip())
    return int(match.group(1)) if match else None


def key_set(value: Any) -> set[str] | None:
    """M.2 anahtarı: "M" → {"M"}; "B+M" → {"B", "M"} (hepsini kapsar)."""
    if is_unknown(value):
        return None
    return {
        part.strip().upper() for part in str(value).replace("&", "+").split("+") if part.strip()
    }


def norm(value: Any) -> str:
    return str(value).strip().casefold()
