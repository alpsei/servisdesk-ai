"""TC-U-22, TC-U-23: geçmiş servis analizi."""

from decimal import Decimal

import pytest

from app.domain.history_stats import HistoryRecord, analyze_history
from app.domain.money import tl_to_kurus


def record(rid, status="DELIVERED", tl=None, days=None, kurus=None):
    cost = tl_to_kurus(tl) if tl is not None else kurus
    return HistoryRecord(rid, status, cost, days)


@pytest.mark.tc("TC-U-22")
@pytest.mark.req("FR-16")
@pytest.mark.level("unit")
def test_average_of_three_complete_records():
    records = [
        record("H1", tl="1000", days=1),
        record("H2", tl="1500", days=2),
        record("H3", tl="2000", days=3),
    ]
    stats = analyze_history(records)
    assert stats.sufficient and stats.usable_count == 3
    assert stats.avg_cost_kurus == 150_000  # 1.500,00 TL
    assert stats.avg_days == Decimal("2.0") and str(stats.avg_days) == "2.0"
    assert stats.source_ids == ("H1", "H2", "H3")

    four = analyze_history(records + [record("H4", tl="2000", days=4)])
    assert four.avg_cost_kurus == 162_500 and four.avg_days == Decimal("2.5")
    assert four.source_ids == ("H1", "H2", "H3", "H4")

    # yarım kuruş yukarı: (1+1+2+2)/4 = 1,5 kr → 2 kr; süre (1+1+2+2)/4 = 1,5 gün
    half = analyze_history(
        [
            record(f"H{i}", kurus=k, days=d)
            for i, (k, d) in enumerate([(1, 1), (1, 1), (2, 2), (2, 2)])
        ]
    )
    assert half.avg_cost_kurus == 2 and half.avg_days == Decimal("1.5")
    # (1+1+2)/3 = 1,33 kr → 1 kr; (0+0+1)/3 = 0,33 gün → 0,3
    low = analyze_history(
        [record("A", kurus=1, days=0), record("B", kurus=1, days=0), record("C", kurus=2, days=1)]
    )
    assert low.avg_cost_kurus == 1 and low.avg_days == Decimal("0.3")


@pytest.mark.tc("TC-U-23")
@pytest.mark.req("FR-16")
@pytest.mark.level("unit")
def test_insufficient_history_produces_no_numbers():
    full = [
        record("H1", tl="1000", days=1),
        record("H2", tl="1500", days=2),
        record("H3", tl="2000", days=3),
    ]
    cases = [
        [],
        full[:2],
        full[:2] + [record("H3", tl=None, days=3)],  # maliyeti boş → 2 dolu
        full[:2] + [record("H3", tl="2000", days=None)],  # süresi boş
        full[:2]
        + [record("R1", "RETURNED_UNREPAIRED", tl="500", days=1)] * 3,  # iade kayıtları sayılmaz
        full[:2] + [record("P1", "IN_REPAIR", tl="500", days=1)],  # tamamlanmamış
    ]
    for records in cases:
        stats = analyze_history(records)
        assert stats.sufficient is False
        assert stats.avg_cost_kurus is None and stats.avg_days is None and stats.source_ids == ()
    assert analyze_history(full[:2]).usable_count == 2

    # boş alanlı/iade kayıtları hesaba girmez, yeterli kayıt varsa ortalama yalnız dolulardan
    mixed = analyze_history(
        full + [record("X", tl=None, days=1), record("R", "RETURNED_UNREPAIRED", tl="9000", days=9)]
    )
    assert mixed.avg_cost_kurus == 150_000 and mixed.source_ids == ("H1", "H2", "H3")
