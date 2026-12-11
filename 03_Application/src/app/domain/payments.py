"""Ödeme kuralları (ADR-10/4): kısmi ödeme serbest, toplam nihai tutarı aşamaz."""

from __future__ import annotations

from app.domain.errors import TransitionError, ValidationError
from app.domain.money import format_tl
from app.domain.state_machine import Status

PAYMENT_STATUSES = frozenset({Status.APPROVED, Status.IN_REPAIR, Status.READY})


def validate_payment(
    amount_kurus: int, final_amount_kurus: int, paid_kurus: int, status: Status | str
) -> int:
    """Ödemeyi kabul ederse tutarı döner; aksi halde açıklayıcı hata verir."""
    if Status(status) not in PAYMENT_STATUSES:
        raise TransitionError(
            "Ödeme yalnız tamir onaylandı, tamirde veya teslime hazır durumlarında alınabilir."
        )
    if isinstance(amount_kurus, bool) or not isinstance(amount_kurus, int):
        raise ValidationError("Ödeme tutarı kuruş cinsinden tamsayı olmalı.")
    if amount_kurus <= 0:
        raise ValidationError("Ödeme tutarı sıfırdan büyük olmalı.")
    remaining = final_amount_kurus - paid_kurus
    if amount_kurus > remaining:
        raise ValidationError(f"Ödeme kalan tutarı aşıyor (kalan: {format_tl(max(remaining, 0))}).")
    return amount_kurus
