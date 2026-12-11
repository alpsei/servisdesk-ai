"""Girdi doğrulama kuralları (BR-01, adet)."""

from __future__ import annotations

from app.domain.errors import ValidationError

FAULT_MIN_LEN = 10
FAULT_MAX_LEN = 500


def validate_fault_description(text: str) -> str:
    """Boşlukları kırpar; uzunluk 10–500 değilse reddeder. Kırpılmış metni döner (BR-01)."""
    if not isinstance(text, str):
        raise ValidationError("Arıza açıklaması metin olmalı.")
    cleaned = text.strip()
    if not FAULT_MIN_LEN <= len(cleaned) <= FAULT_MAX_LEN:
        raise ValidationError(
            f"Arıza açıklaması {FAULT_MIN_LEN}-{FAULT_MAX_LEN} karakter olmalı "
            f"(şu an {len(cleaned)})."
        )
    return cleaned


def validate_quantity(qty: int) -> int:
    """Adet pozitif tamsayı olmalı; bool ve float reddedilir."""
    if isinstance(qty, bool) or not isinstance(qty, int):
        raise ValidationError("Adet tamsayı olmalı.")
    if qty < 1:
        raise ValidationError("Adet en az 1 olmalı.")
    return qty
