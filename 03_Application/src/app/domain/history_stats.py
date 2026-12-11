"""Geçmiş servis analizi: yetersiz veride tahmin yok; ortalamalar tamsayı aritmetiğiyle (FR-16)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.domain.state_machine import Status

MIN_RECORDS = 3


@dataclass(frozen=True)
class HistoryRecord:
    record_id: str
    status: str
    final_kurus: int | None
    duration_days: int | None


@dataclass(frozen=True)
class HistoryStats:
    sufficient: bool
    usable_count: int
    avg_cost_kurus: int | None = None
    avg_days: Decimal | None = None  # 1 ondalık, yarım yukarı
    source_ids: tuple[str, ...] = ()


def _usable(record: HistoryRecord) -> bool:
    """Yalnız tamamlanmış (DELIVERED) ve ücret + süresi dolu kayıtlar sayılır."""
    return (
        record.status == Status.DELIVERED
        and record.final_kurus is not None
        and record.duration_days is not None
    )


def analyze_history(records: Iterable[HistoryRecord]) -> HistoryStats:
    usable = [r for r in records if _usable(r)]
    if len(usable) < MIN_RECORDS:
        return HistoryStats(sufficient=False, usable_count=len(usable))
    n = len(usable)
    cost_sum = sum(r.final_kurus for r in usable)
    day_sum = sum(r.duration_days for r in usable)
    # yarım yukarı: round(a/b) = (2a + b) // 2b  (negatif olmayan değerler için)
    avg_cost = (2 * cost_sum + n) // (2 * n)
    avg_tenths = (20 * day_sum + n) // (2 * n)
    return HistoryStats(
        sufficient=True,
        usable_count=n,
        avg_cost_kurus=avg_cost,
        avg_days=Decimal(avg_tenths).scaleb(-1),
        source_ids=tuple(r.record_id for r in usable),
    )
