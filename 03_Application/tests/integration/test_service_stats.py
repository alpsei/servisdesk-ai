"""TC-I-09: istatistikler veritabanından; teslim ve tamirsiz iade ayrı sayılır (FR-18)."""

import pytest

from app.services import service_flow as sf
from app.services.errors import ForbiddenError
from app.services.stats import admin_stats


@pytest.mark.tc("TC-I-09")
@pytest.mark.req("FR-18", "BR-16")
@pytest.mark.level("integration")
def test_stats_read_real_rows_and_only_admin_may_ask(flow):
    with flow.app.state.session_factory() as db:  # kayıt yokken sıfır
        zero = admin_stats(db, flow.admin)
    assert zero.revenue.revenue_kurus == 0 and zero.revenue.completed_repairs == 0

    code = flow.product("PRD-T1", price_kurus=75_000, stock=5)
    done = flow.to_approved(flow.create(), [(code, 2)], 50_000, 1000).tracking_no
    sf.record_payment(flow.factory, flow.staff, done, 180_000)
    sf.start_repair(flow.factory, flow.staff, done)
    sf.mark_ready(flow.factory, flow.staff, done)
    sf.deliver(flow.factory, flow.staff, done)
    returned = flow.to_awaiting(flow.create(), [(code, 2)]).tracking_no
    sf.return_unrepaired(flow.factory, flow.staff, returned, "Onarılamıyor")

    with flow.app.state.session_factory() as db:
        stats = admin_stats(db, flow.admin)
        assert stats.revenue.completed_repairs == 1 and stats.revenue.revenue_kurus == 180_000
        assert stats.revenue.returned_unrepaired == 1  # ayrı sayılır, gelire katkısı yok
        assert stats.status_counts == {"DELIVERED": 1, "RETURNED_UNREPAIRED": 1}
        assert (stats.product_count, stats.stock_units, stats.out_of_stock) == (1, 5, 0)
        for actor in (flow.staff, flow.create().customer):
            with pytest.raises(ForbiddenError):
                admin_stats(db, actor)
