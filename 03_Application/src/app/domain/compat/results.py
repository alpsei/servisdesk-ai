"""Ortak tipler: karar, sonuç ve bulgu toplayıcı (karar önceliği: çelişki > eksik > uyumlu)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.domain.compat.parsing import is_unknown, to_number


class Verdict(Enum):
    COMPATIBLE = "COMPATIBLE"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class CompatResult:
    verdict: Verdict
    reasons: tuple[str, ...] = ()  # Türkçe, kullanıcıya gösterilir
    conflicts: tuple[str, ...] = ()  # doğrulanmış çelişki kodları (RAM_TYPE_MISMATCH ...)
    missing_fields: tuple[str, ...] = ()  # "device.alan" / "product.alan"
    notes: tuple[str, ...] = ()  # uyarılar; kararı değiştirmez


class Findings:
    """Kuralların bulgularını toplar; sonucu önceliğe göre üretir."""

    def __init__(self) -> None:
        self.conflicts: list[str] = []
        self.missing: list[str] = []
        self.notes: list[str] = []
        self.reasons_text: list[str] = []

    def conflict(self, code: str, reason: str) -> None:
        self.conflicts.append(code)
        self.reasons_text.append(reason)

    def note(self, text: str) -> None:
        self.notes.append(text)

    def require(
        self,
        specs: Mapping[str, Any],
        owner: str,
        text: tuple[str, ...] = (),
        numbers: tuple[str, ...] = (),
    ) -> None:
        """Kritik alanlar yoksa veya okunamıyorsa eksik sayılır (tahmin yapılmaz)."""
        for key in text:
            if is_unknown(specs.get(key)):
                self.add_missing(f"{owner}.{key}")
        for key in numbers:
            if to_number(specs.get(key)) is None:
                self.add_missing(f"{owner}.{key}")

    def extend(self, other: Findings) -> None:
        """Başka bir toplayıcının bulgularını ekler."""
        self.conflicts += other.conflicts
        self.reasons_text += other.reasons_text
        self.notes += other.notes
        for name in other.missing:
            self.add_missing(name)

    def add_missing(self, name: str) -> None:
        if name not in self.missing:
            self.missing.append(name)

    def result(self) -> CompatResult:
        missing = tuple(dict.fromkeys(self.missing))
        notes = tuple(self.notes)
        conflicts = tuple(self.conflicts)
        reasons = list(self.reasons_text)
        reasons += [f"Eksik bilgi: {name}" for name in missing]
        if conflicts:
            verdict = Verdict.INCOMPATIBLE
        elif missing:
            verdict = Verdict.UNCERTAIN
        else:
            verdict = Verdict.COMPATIBLE
            reasons = ["Teknik koşullar sağlandı."]
        return CompatResult(verdict, tuple(reasons), conflicts, missing, notes)
