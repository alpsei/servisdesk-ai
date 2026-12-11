"""TC-U-29: gelir raporu."""

import pytest

from app.domain.reports import ServiceFinancial, revenue_report


@pytest.mark.tc("TC-U-29")
@pytest.mark.req("FR-18", "BR-16")
@pytest.mark.level("unit")
def test_revenue_only_from_delivered_returns_counted_separately():
    report = revenue_report(
        [
            ServiceFinancial("DELIVERED", 180_000),
            ServiceFinancial("RETURNED_UNREPAIRED", 180_000),  # teklif tutarı gelir değildir
            ServiceFinancial("IN_REPAIR", None),
        ]
    )
    assert report.revenue_kurus == 180_000
    assert report.completed_repairs == 1
    assert report.returned_unrepaired == 1

    empty = revenue_report([])
    assert (empty.revenue_kurus, empty.completed_repairs, empty.returned_unrepaired) == (0, 0, 0)
    only_return = revenue_report([ServiceFinancial("RETURNED_UNREPAIRED", 500)])
    assert only_return.revenue_kurus == 0 and only_return.returned_unrepaired == 1
    assert (
        revenue_report([ServiceFinancial("DELIVERED", None)]).revenue_kurus == 0
    )  # ücretsiz teslim
