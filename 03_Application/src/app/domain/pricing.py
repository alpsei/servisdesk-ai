"""Teklif hesabı. Tüm tutarlar tamsayı kuruş; indirim basis point (1 bp = %0,01)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.errors import ValidationError
from app.domain.validation import validate_quantity

MAX_DISCOUNT_BP = 3000  # %30 (BR-03)


@dataclass(frozen=True)
class QuoteLine:
    unit_price_kurus: int
    qty: int


@dataclass(frozen=True)
class QuoteTotals:
    parts_kurus: int
    labor_kurus: int
    subtotal_kurus: int
    discount_bp: int
    discount_kurus: int
    final_kurus: int


def _non_negative_int(value: int, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{label} kuruş cinsinden tamsayı olmalı.")
    if value < 0:
        raise ValidationError(f"{label} negatif olamaz.")
    return value


def calculate_quote(lines: Iterable[QuoteLine], labor_kurus: int, discount_bp: int) -> QuoteTotals:
    """nihai = (ara × (10000 − bp) + 5000) // 10000  → yarım kuruş yukarı yuvarlanır."""
    labor = _non_negative_int(labor_kurus, "İşçilik")
    if isinstance(discount_bp, bool) or not isinstance(discount_bp, int):
        raise ValidationError("İndirim basis point cinsinden tamsayı olmalı.")
    if not 0 <= discount_bp <= MAX_DISCOUNT_BP:
        raise ValidationError("İndirim %0 ile %30 arasında olmalı.")

    parts = 0
    for line in lines:
        price = _non_negative_int(line.unit_price_kurus, "Parça fiyatı")
        parts += price * validate_quantity(line.qty)

    subtotal = parts + labor
    final = (subtotal * (10000 - discount_bp) + 5000) // 10000
    return QuoteTotals(parts, labor, subtotal, discount_bp, subtotal - final, final)
