"""Stok düşümü: stok asla negatif olmaz (BR-07)."""

from __future__ import annotations

from app.domain.errors import StockError, ValidationError
from app.domain.validation import validate_quantity


def deduct(stock: int, qty: int) -> int:
    """Yeni stok miktarını döner; yetersizse StockError (stok değişmez)."""
    if isinstance(stock, bool) or not isinstance(stock, int) or stock < 0:
        raise ValidationError("Stok sıfır veya pozitif tamsayı olmalı.")
    validate_quantity(qty)
    if qty > stock:
        raise StockError(f"Yetersiz stok: istenen {qty}, mevcut {stock}.")
    return stock - qty
