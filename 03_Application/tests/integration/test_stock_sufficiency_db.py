"""UAT TC-A-06 yeniden üretimi: DEV-01 + RAM + 32 GB + 5.000 TL, PRD-04 stok 1 / 2 adet gerekir."""

import pytest

from app.domain.compat.filters import ListingStatus
from app.models import User
from app.services.catalog import search_hardware

ADMIN = User(id=1, role="ADMIN")


@pytest.fixture
def db(app, seeded):
    with app.state.session_factory() as session:
        yield session


def find(db, **kw):
    return search_hardware(db, ADMIN, **kw)


def listed(result):
    return {r.item.code for r in result.listed}


def statuses(result):
    return {
        r.item.code: r.item.status for r in (*result.listed, *result.uncertain, *result.excluded)
    }


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-14")
@pytest.mark.level("integration")
@pytest.mark.supporting("TC-A-06 / CR-01 regresyonu; gerçek DB, LLM yok")
def test_insufficient_stock_never_listed_even_without_stock_flag(db):
    result = find(db, device_code="DEV-01", category="RAM", target_gb_text="32", budget_text="5000")
    assert "PRD-04" not in listed(result)
    assert statuses(result)["PRD-04"] is ListingStatus.EXCLUDED_STOCK
    row = next(r for r in result.excluded if r.item.code == "PRD-04")
    assert "Stok yetersiz (stok 1, gereken 2)" in row.reasons
