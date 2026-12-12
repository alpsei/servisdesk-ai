"""Takip numarası: SRV-YYYYMMDD-NNNNN (günlük sıra). Saf fonksiyonlar; saat ve DB yok."""

from __future__ import annotations

import re
from datetime import date

from app.domain.errors import ValidationError

_PATTERN = re.compile(r"SRV-([0-9]{8})-([0-9]{5})")
MAX_DAILY_SEQUENCE = 99999


def format_tracking_no(day: date, seq: int) -> str:
    if isinstance(seq, bool) or not isinstance(seq, int) or not 1 <= seq <= MAX_DAILY_SEQUENCE:
        raise ValidationError(f"Günlük sıra 1-{MAX_DAILY_SEQUENCE} arasında olmalı.")
    return f"SRV-{day:%Y%m%d}-{seq:05d}"


def is_tracking_no(text: str) -> bool:
    return isinstance(text, str) and _PATTERN.fullmatch(text) is not None


def day_prefix(day: date) -> str:
    """O güne ait tüm numaraların ortak öneki (veritabanında LIKE araması için)."""
    return f"SRV-{day:%Y%m%d}-"


def next_tracking_no(day: date, last_no: str | None) -> str:
    """O günün son numarasından (yoksa None) bir sonrakini üretir."""
    if last_no is None:
        return format_tracking_no(day, 1)
    match = _PATTERN.fullmatch(last_no)
    if not match or not last_no.startswith(day_prefix(day)):
        raise ValidationError("Son takip numarası bu güne ait geçerli bir numara değil.")
    return format_tracking_no(day, int(match.group(2)) + 1)
